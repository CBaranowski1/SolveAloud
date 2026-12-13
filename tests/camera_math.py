"""Exercise the scanner's Java byte transforms without a headset. Requires a JDK or --ecj PATH."""
import argparse
from pathlib import Path
import subprocess
import tempfile

CAMERA = Path(__file__).resolve().parents[1] / 'app/src/main/java/study/solvealoud/quest/PageCamera.java'
HEAD = """
import java.nio.ByteBuffer;
import java.util.Arrays;

class CameraMath {
"""
TEST = """
    static void conversion(int w, int h, int pixel, int padding, int offset, int step, int angle) {
        int row = w * pixel + padding, start = 3;
        // Last row has no trailing padding. Android YUV buffers have this property.
        ByteBuffer input = ByteBuffer.allocateDirect(h * row + start - padding - pixel + 1);
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++)
            input.put(start + y * row + x * pixel, (byte) (y * 13 + x * 17));
        input.position(start);
        byte[] output = new byte[offset + w * h * step];
        Arrays.fill(output, (byte) 0xab);
        copyPlane(input, pixel, row, w, h, output, offset, step, angle);
        int width = angle % 180 == 0 ? w : h;
        int height = angle % 180 == 0 ? h : w;
        for (int y = 0; y < height; y++) for (int x = 0; x < width; x++) {
            // Invert the rotation independently.
            int sx = angle == 0 ? x : angle == 90 ? y : angle == 180 ? w - 1 - x : w - 1 - y;
            int sy = angle == 0 ? y : angle == 90 ? h - 1 - x : angle == 180 ? h - 1 - y : x;
            int cursor = (y * width + x) * step + offset;
            if (output[cursor] != (byte) (sy * 13 + sx * 17))
                throw new AssertionError("Bad pixel at angle " + angle + " for " + x + "," + y);
            if (step == 2 && output[cursor+1] != (byte) 0xab) throw new AssertionError("Channel overlap");
        }
    }

    static void sharpness() {
        int w = 1728, h = 1728, row = w + 48;
        ByteBuffer sharp = ByteBuffer.allocateDirect(h * row);
        ByteBuffer blur = ByteBuffer.allocateDirect(h * row);
        ByteBuffer flat = ByteBuffer.allocateDirect(h * row);
        for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
            int i = y * row + x, box = 0;
            for (int dx = -3; dx <= 3; dx++) box += (x + dx + 17) % 17 < 6 ? 35 : 243;
            sharp.put(i, (byte) (x % 17 < 6 ? 35 : 243));
            blur.put(i, (byte) (box / 7));
            flat.put(i, (byte) 255);
        }
        double a = detail(sharp, row, 1, w, h);
        double b = detail(blur, row, 1, w, h);
        double c = detail(flat, row, 1, w, h);
        if (!(a > b && b > c && c == 0)) throw new AssertionError("Scores: " + a + " " + b + " " + c);
    }

    public static void main(String[] args) {
        int count = 0;
        for (int angle : new int[]{0, 90, 180, 270})
            for (int pixel : new int[]{1, 2, 3})
                for (int step : new int[]{1, 2})
                    for (int offset : new int[]{0, 1, 17})
                        for (int skip : new int[]{0, 4, 16})
                            for (int w : new int[]{2, 4, 100, 640, 1280, 1728}) {
                                conversion(w, w > 2 ? w * 3 / 4 : 2, pixel, skip, offset, step, angle);
                                count++;
                            }
        sharpness();
        System.out.println("Passed " + count + " plane conversions and sharpness ranking.");
    }
}
"""


def method(source, name):
    start = source.index('    private static ' + name + '(')
    end = source.index('\n    }', start) + 6
    return source[start:end] + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ecj')
    compiler = parser.parse_args().ecj
    cmd = ['java', '-jar', compiler, '-8', '-proc:none'] if compiler else ['javac']
    source = CAMERA.read_text(encoding='utf-8')
    with tempfile.TemporaryDirectory() as tmp:
        java = Path(tmp) / 'CameraMath.java'
        java.write_text(HEAD + method(source, 'double detail') + method(source, 'void copyPlane') + TEST, encoding='utf-8')
        subprocess.run(cmd + ['-encoding', 'UTF-8', '-d', tmp, str(java)], check=True)
        subprocess.run(['java', '-Xmx256m', '-XX:MaxDirectMemorySize=128M', '-cp', tmp, 'CameraMath'], check=True)


if __name__ == '__main__':
    main()
