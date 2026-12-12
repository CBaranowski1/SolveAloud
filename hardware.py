"""Read local hardware details and select a llama.cpp device. No network calls."""
import ctypes
import json
import os
from pathlib import Path
import platform
import re
import subprocess

GIB = 2**30


def windows_graphics():
    """Read 64-bit adapter sizes. Win32_VideoController.AdapterRAM overflows at 4 GiB."""
    import winreg
    root = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
    cards = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,root) as devices:
            for i in range(winreg.QueryInfoKey(devices)[0]):
                sub = winreg.EnumKey(devices,i)
                if not sub.isdecimal():
                    continue
                try:
                    with winreg.OpenKey(devices,sub) as adapter:
                        name = clean(winreg.QueryValueEx(adapter,"DriverDesc")[0])
                        size = winreg.QueryValueEx(adapter,"HardwareInformation.qwMemorySize")[0]
                        if isinstance(size,bytes):
                            size = int.from_bytes(size,"little")
                        if isinstance(size,int) and 0 < size < 2048*GIB:
                            cards[name] = size
                except OSError:
                    continue
    except OSError:
        pass
    return cards


def probe(*args):
    """Only run known read-only local tools. Do not include raw errors in reports."""
    try:
        result = subprocess.run([str(x) for x in args], capture_output=True,
                                timeout=8, text=True, errors="replace")
        return result.stdout.strip() if result.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def clean(value):
    return re.sub(r"[^A-Za-z0-9 .@_+()/-]", "", str(value))[:96].strip()


def read_file(path):
    try:
        return Path(path).read_text(errors="replace")
    except OSError:
        return ""


def detect():
    system = platform.system()
    arch = platform.machine().lower()
    win = Path(os.getenv("SystemRoot", "C:/Windows")) / "System32"
    cpu, gpu, cores, ram, free = "unknown", [], 0, 0, 0
    cards = {}
    vulkan = False
    smi = None
    if system == "Windows":
        arch = os.environ.get("PROCESSOR_ARCHITEW6432", arch).lower()
        script = ("$p=Get-CimInstance Win32_Processor; "
                  "@{cpu=@($p)[0].Name; cores=($p|Measure-Object NumberOfCores -Sum).Sum; "
                  "gpu=@((Get-CimInstance Win32_VideoController).Name)} | ConvertTo-Json -Compress")
        data = probe(win / "WindowsPowerShell/v1.0/powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script)
        try:
            info = json.loads(data)
            cpu = clean(info["cpu"])
            gpu = [clean(s) for s in info["gpu"] if s]
            cores = int(info["cores"])
        except (KeyError, TypeError, ValueError):
            cpu = clean(os.environ.get("PROCESSOR_IDENTIFIER", "unknown"))
        class Memory(ctypes.Structure):
            _fields_ = [("length",ctypes.c_uint32),("load",ctypes.c_uint32),("values",ctypes.c_uint64 * 7)]
        mem = Memory()
        mem.length = ctypes.sizeof(mem)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            ram, free = mem.values[0], mem.values[1]
        cards = windows_graphics()
        gpu = gpu or list(cards)
        vulkan = (win / "vulkan-1.dll").is_file() and bool(gpu)
        smi = next((p for p in [win / "nvidia-smi.exe", Path(os.getenv("ProgramFiles","C:/Program Files")) /
                                "NVIDIA Corporation/NVSMI/nvidia-smi.exe"] if p.is_file()), None)
    elif system == "Darwin":
        def sysctl(name):
            return probe("/usr/sbin/sysctl", "-n", name)
        if sysctl("hw.optional.arm64") == "1":
            arch = "arm64"
        cpu = clean(sysctl("machdep.cpu.brand_string"))
        gpu = [cpu + " integrated Metal"] if arch == "arm64" else ["macOS graphics"]
        ram = int(sysctl("hw.memsize") or 0)
        cores = int(sysctl("hw.perflevel0.physicalcpu") or sysctl("hw.physicalcpu") or 0)
    elif system == "Linux":
        cpuinfo = read_file("/proc/cpuinfo")
        names = re.findall(r"^model name\s*:\s*(.+)",cpuinfo,re.M)
        cpu = clean(names[0]) if names else clean(arch)
        physical = re.findall(r"^physical id\s*:\s*(\d+)",cpuinfo,re.M)
        coreids = re.findall(r"^core id\s*:\s*(\d+)",cpuinfo,re.M)
        cores = len(set(zip(physical,coreids)))
        mem = dict(re.findall(r"^(MemTotal|MemAvailable):\s*(\d+)",read_file("/proc/meminfo"),re.M))
        ram, free = (int(mem.get(k,0))*1024 for k in ("MemTotal","MemAvailable"))
        limit = read_file("/sys/fs/cgroup/memory.max").strip()
        if limit.isdecimal() and int(limit) < ram:
            ram = int(limit)
            used = read_file("/sys/fs/cgroup/memory.current").strip()
            free = max(0,ram-int(used)) if used.isdecimal() else 0
        gpu = [clean(line.split(": ",1)[1].split(" (rev")[0]) for line in probe("/usr/bin/lspci").splitlines()
               if re.search(r"(VGA compatible controller|3D controller|Display controller): ",line)]
        vulkan = bool(gpu and list(Path("/dev/dri").glob("renderD*")) and
                      list(Path("/usr/share/vulkan/icd.d").glob("*.json")))
        smi = next((p for p in [Path("/usr/bin/nvidia-smi"),Path("/usr/lib/wsl/lib/nvidia-smi")] if p.is_file()), None)
    cuda, cap, vram, vfree = (0,0), 0, 0, 0
    if smi:
        data = probe(smi,"--query-gpu=name,memory.total,memory.free,compute_cap","--format=csv,noheader,nounits")
        version = re.search(r"CUDA Version:\s*(\d+)\.(\d+)",probe(smi))
        if version:
            cuda = tuple(map(int,version.groups()))
        for line in data.splitlines():
            fields = [s.strip() for s in line.split(",")]
            if len(fields) != 4:
                continue
            name,total,available,cc = fields
            if clean(name) not in gpu:
                gpu.append(clean(name))
            try:
                if float(cc) > cap:
                    cap = float(cc)
                if int(total)*2**20 > vram:
                    vram, vfree = int(total)*2**20, int(available)*2**20
            except ValueError:
                pass
    logical = len(os.sched_getaffinity(0)) if hasattr(os,"sched_getaffinity") else (os.cpu_count() or 1)
    arch = {"x86_64":"x64","amd64":"x64","aarch64":"arm64"}.get(arch,arch)
    threads = max(1,min(12,logical,cores or (logical+1)//2))
    return dict(cards=cards,system=system,arch=arch,cpu=cpu,gpu=gpu,logical=logical,threads=threads,
                ram=ram,free=free,vulkan=vulkan,cuda=cuda,cap=cap,vram=vram,vfree=vfree)


def discrete(name):
    # Avoid counting system memory a second time for integrated Radeon graphics.
    return bool(re.search(r"\b(?:RX\s*\d{3,4}(?!\d)|Radeon (?:Pro|VII)|RTX|GTX|Quadro|Tesla|Arc [AB]\d{3})",name,re.I))


def choose(hw, listing, requested="auto"):
    """Use only device IDs advertised by this actual llama-server build."""
    devices = []
    for device, label, total, available in re.findall(
            r"^\s*((?:Vulkan|CUDA|Metal)\d*): (.+) \((\d+) MiB, (\d+) MiB free\)",listing,re.M|re.I):
        family = device.rstrip("0123456789").lower()
        name = clean(label)
        if requested not in ("auto",family):
            continue
        dedicated = discrete(name) or family=="cuda" and not re.search("GB10|Tegra",name,re.I)
        size,free = int(total)*2**20,int(available)*2**20
        if family=="vulkan" and not dedicated and requested=="auto":
            continue
        if family=="vulkan" and re.search(r"Radeon (?:RX )?\d{3,4}M Graphics",name,re.I):
            continue
        size = min(size,hw["cards"].get(name,size))
        devices.append((int(dedicated),int(family=="cuda"),size,device,name,min(free,size),family))
    hw["device"] = ""
    if not devices:
        if requested in ("vulkan","metal","cuda"):
            raise ValueError("The chosen backend has no matching device. Try --backend auto.")
        return "cpu"
    dedicated,_,size,device,name,free,backend = max(devices)
    hw["device"],hw["device_name"] = device,name
    hw["vram"],hw["vfree"] = (size,free) if dedicated else (0,0)
    if name not in hw["gpu"]:
        hw["gpu"].append(name)
    return backend


def report(hw,backend):
    ram, free = hw["ram"]/GIB,hw["free"]/GIB
    selected = bool(hw.get("device"))
    vram = hw["vram"]/GIB if selected else 0
    vfree = hw["vfree"]/GIB if selected else 0
    capacity = ram + max(0,vram-2)
    current = free + max(0,vfree-2)
    rating = ("Memory unknown" if not ram else "May page heavily or fail" if capacity < 38
              else "Close other apps first" if free and current < 38
              else "Limited headroom" if capacity < 48 else "Likely to fit")
    lines = ["OS: {} {}".format(hw["system"],hw["arch"]),
             "CPU: {} ({} logical cores)".format(hw["cpu"],hw["logical"]),
             "RAM: {:.1f} GiB".format(ram) + (" ({:.1f} GiB available)".format(free) if free else ""),
             "GPU: " + (", ".join(hw["gpu"]) or "No supported GPU identified")]
    for name,size in hw["cards"].items():
        if discrete(name):
            lines.append("Dedicated memory reported for {}: {:.1f} GiB".format(name,size/GIB))
    if selected:
        lines.append("Selected device: {} / {}".format(hw["device"],hw["device_name"]))
    if vram:
        lines.append("Dedicated GPU memory: {:.1f} GiB, {:.1f} GiB currently free. Target margin 2 GiB.".format(vram,vfree))
    lines.extend(["Profile: {} with {} CPU threads and a 16,384-token context.".format(backend,hw["threads"]),
                  "Estimated fit: {}. Model weights alone are 33.08 GiB.".format(rating),
                  "This estimate does not benchmark speed or guarantee allocation."])
    return lines
