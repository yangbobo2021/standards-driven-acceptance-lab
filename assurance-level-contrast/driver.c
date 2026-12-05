#include <stdio.h>

int notice(int fresh, int primary, int backup, int score, int replay, int cycle);

int main(void)
{
    int fresh, primary, backup, score, replay, cycle;
    int scanned = 0;
    while ((scanned = scanf("%d%d%d%d%d%d", &fresh, &primary, &backup, &score, &replay, &cycle)) == 6)
        printf("%d\n", notice(fresh, primary, backup, score, replay, cycle));
    return scanned == EOF ? 0 : 2;
}
