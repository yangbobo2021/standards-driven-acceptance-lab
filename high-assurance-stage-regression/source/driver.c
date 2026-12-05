#include <stdio.h>
#include <string.h>

int indicator(int first, int second);

static int is_bit(const char *value) {
    return strcmp(value, "0") == 0 || strcmp(value, "1") == 0;
}

int main(int argc, char **argv) {
    if (argc != 3 || !is_bit(argv[1]) || !is_bit(argv[2])) {
        return 2;
    }
    printf("%d\n", indicator(argv[1][0] == '1', argv[2][0] == '1'));
    return 0;
}
