#include <stdbool.h>
#include <stdio.h>

bool ready(bool evidence, bool reviewed, bool open_defect);

int main(int argc, char **argv)
{
    if (argc != 4) {
        return 2;
    }
    puts(ready(argv[1][0] == '1', argv[2][0] == '1', argv[3][0] == '1') ? "Ready" : "Hold");
    return 0;
}
