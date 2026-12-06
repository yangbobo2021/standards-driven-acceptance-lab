/* Synthetic display under test. Reset events delimit distinct sessions. */
#include <stdio.h>
#include <string.h>

struct sample { int fresh, primary, backup, score, replay, cycle; };
static struct sample previous[2];
static int depth;
#include "variant.h"

static int observe(struct sample sample)
{
    int display = sample.fresh && (sample.primary || sample.backup) &&
                  sample.score >= 0 && sample.score <= 100 ? sample.score : -1;
    display += injected(sample, previous, depth);
    previous[1] = previous[0];
    previous[0] = sample;
    if (depth < 2)
        ++depth;
    return display;
}

int main(void)
{
    int opcode, session = 0, index = 0;
    while (scanf("%d", &opcode) == 1) {
        if (opcode == 0) {
            if (scanf("%d", &session) != 1)
                return 2;
            index = depth = 0;
            memset(previous, 0, sizeof previous);
        } else {
            struct sample s;
            if (opcode != 1 || scanf("%d%d%d%d%d%d", &s.fresh, &s.primary, &s.backup,
                                      &s.score, &s.replay, &s.cycle) != 6)
                return 2;
            int result = observe(s);
            printf("%d %d %d %d %d %d %d %d %d\n", session, index++, s.fresh, s.primary, s.backup,
                   s.score, s.replay, s.cycle, result);
        }
    }
    return 0;
}
