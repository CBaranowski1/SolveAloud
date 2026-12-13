# Worked answers to the 45 STEM questions

The IDs below count lines from 1 in [heldout.jsonl](../stem/heldout.jsonl). Each table gives the calculation in the requested units and the number the grader expects. The final column omits units because the benchmark requests a number alone.

These are independent reference solutions. To check them against the original answer key, run `python3 tests/check_stem_key.py` from the repository root. The [checker](../tests/check_stem_key.py) recomputes all 45 answers without starting the tutor or reading its predictions. Use the [evaluation report](STEM-RESULTS.md) to assess the model.

## Where the original comparison went wrong

In the [first completed paired test](paired-numeric.json), both versions missed **1, 3, 20, 22 and 30**. The original model also missed **14 and 33**. The adapter corrected those two but missed **38**. Neither version left a blank in that comparison. The working below shows how to check each of these results.

## Mathematics

| ID | Question | How to check it | Answer |
| ---: | --- | --- | ---: |
| 1 | Derivative at 1 | Apply the chain rule to the composite function. The cube gives $3(3x+1)^2$ and the inside contributes a factor of 3. At $x=1$, the product is $3(4^2)(3)$. | **144** |
| 10 | Tenth term | It takes nine steps to move from term 1 to term 10. Compute $31+9(-4)$. | **-5** |
| 14 | Triangular determinant | The determinant of a triangular matrix is the product of its diagonal entries. Here that is $2(-3)(5)$. | **-30** |
| 16 | Circumference | Insert the specified value of $\pi$ into $2\pi r$ to get $2(22/7)(7)$. | **44** |
| 19 | Least common multiple | Factor $18=2\cdot3^2$ and $24=2^3\cdot3$. Take the higher power of each prime, $2^3\cdot3^2$. | **72** |
| 22 | Dot product | Multiply corresponding entries and add. The three contributions are $2(5)=10$, $(-3)(1)=-3$ and $4(-2)=-8$. | **-1** |
| 30 | Count integer solutions | Subtract 1 and divide by 2 to obtain $-2<x\le 4$. The eligible integers are $-1,0,1,2,3,4$. | **6** |
| 31 | Median | Sort the seven entries to obtain $3,4,7,9,12,18,20$. The fourth is the middle entry. | **9** |
| 37 | Limit at 5 | For $x\ne5$, cancel the common factor $x-5$ in $(x-5)(x+5)/(x-5)$. The remaining $x+5$ tends to $5+5$. | **10** |

## Science

| ID | Question | How to check it | Answer |
| ---: | --- | --- | ---: |
| 2 | Spring force | The magnitude in newtons is stiffness times extension, $250(0.08)$. | **20** |
| 5 | Elevator scale | With upward positive, $N-mg=ma$. The scale reads $6(10+2)$ newtons. | **72** |
| 6 | Ion charge | The 17 protons contribute $+17$ and 18 electrons contribute $-18$ in elementary charge units. Neutrons contribute zero. | **-1** |
| 17 | Carts sticking together | Conserve momentum. Divide the initial $2(6)+4(0)$ kg·m/s by the combined $2+4$ kg to get the speed in m/s. | **2** |
| 34 | Pressure | Divide the normal force by area. The pressure is $90/0.3$ pascals. | **300** |
| 41 | Mechanical energy lost | Of the 45 joules lost from potential energy, 39 become kinetic energy. The difference $45-39$ is the energy dissipated in joules. | **6** |
| 42 | Refractive index | Divide vacuum speed by material speed. The units cancel in $300000/200000$. | **1.5** |
| 43 | Round-trip signal time | The signal travels the distance twice. Divide $2(750000)$ km by $300000$ km/s to get seconds. | **5** |
| 44 | Wave speed | The squared speed is $144/0.04=3600$. Take the positive square root for speed in m/s. | **60** |

## Engineering

| ID | Question | How to check it | Answer |
| ---: | --- | --- | ---: |
| 7 | Channel rate | Convert to bits per second, then divide by eight bits per byte. The byte rate is $64(1000)/8$. | **8000** |
| 8 | Production line | Every unit passes through all three stages. The lowest capacity, $\min(90,55,75)$, sets the steady hourly limit. | **55** |
| 13 | Volumetric flow | Multiply mean speed by area. The flow rate in cubic meters per second is $3(0.2)$. | **0.6** |
| 21 | Machine utilization | The shift lasts $8(60)=480$ minutes. The active share as a percentage is $100(330/480)$. | **68.75** |
| 24 | Header overhead | A full frame has $960+40=1000$ bytes. The percentage due to the header is $100(40/1000)$. | **4** |
| 26 | Transformer voltage | The secondary has $100/500$ as many turns as the primary. Multiply 20 volts by that ratio. | **4** |
| 36 | Pulley tension | The four equal vertical forces sum to 240 newtons, so each carries $240/4$ newtons. | **60** |
| 39 | DC power | Multiply volts by amperes. The power is $12(1.5)$ watts. | **18** |
| 45 | Period | One cycle takes $1/250$ seconds. Multiply by $1000$ to convert to milliseconds. | **4** |

## Reasoning

| ID | Question | How to check it | Answer |
| ---: | --- | --- | ---: |
| 3 | Rabbits on the farm | Fourteen chickens would have 28 legs. Each rabbit in place of a chicken adds two legs, so there are $(40-28)/2$ rabbits. The other eight animals are chickens. | **6** |
| 4 | Drying socks | The six equal 45-minute intervals overlap completely. All pairs finish when the first interval ends. | **45** |
| 9 | Ladder rung | Counting down from the top gives 15, 14, 13 and then 12. | **12** |
| 11 | Hexagon diagonals | There are $6(5)/2=15$ unordered vertex pairs. Remove the six adjacent pairs that form the sides. | **9** |
| 23 | Clock angle | Adjacent hour marks are $360/12=30$ degrees apart. At three o’clock the shorter arc spans three marks. | **90** |
| 25 | Garden area | Each side measures $36/4=9$ meters. Square the side length to get square meters. | **81** |
| 32 | Dice sum | The ordered pairs are $(2,6),(3,5),(4,4),(5,3),(6,2)$. | **5** |
| 35 | Price changes | The drop gives $150(0.8)=120$. Apply the rise to that new price, $120(1.2)$. | **144** |
| 38 | Page-number digits | Pages 1 through 9 use nine digits. Pages 10 through 25 include both endpoints and use $2(25-10+1)=32$ more. | **41** |

## Programming

| ID | Question | How to check it | Answer |
| ---: | --- | --- | ---: |
| 12 | Inclusive product | The routine computes $1\cdot2\cdot3\cdot4\cdot5\cdot6$. | **720** |
| 15 | Array storage | The array has $12(15)=180$ cells at four bytes each. Multiply 180 by 4 for the byte count. | **720** |
| 18 | Left shift | Each left shift doubles an unbounded nonnegative integer. Three shifts give $11(2^3)$. | **88** |
| 20 | Comma splitting | Preserving the internal and trailing empty fields gives `["a", "", "b", "c", ""]`. Four separators create five fields. | **5** |
| 27 | Cache hit rate | There are $80-14=66$ hits. Divide by 80 and multiply by 100 for the percentage. | **82.5** |
| 28 | Leaf count | The root starts at depth zero. The number of nodes doubles at each step, so there are $2^5$ leaves at depth five. | **32** |
| 29 | Dictionary keys | Repeated assignments replace values. The distinct keys are `red`, `blue` and `green`. | **3** |
| 33 | Stack operations | The first pop removes 3. After pushing 5 and 7 the stack from bottom to top is `[8, 5, 7]`. The next two pops return 7 and then 5. | **5** |
| 40 | Python zip | Default `zip` stops when the shortest list runs out. The tuple count is $\min(5,8,4)$. | **4** |
