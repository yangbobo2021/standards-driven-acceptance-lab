/* Synthetic bench display; no airborne equipment or interface. */
int notice(int fresh, int primary, int backup, int score, int replay, int cycle)
{
    static int previous_valid;
    static const int adjustment[2][2][2] = {
        {{0, 0}, {0, 0}},
        {{0, 0}, {0, 0}},  /* replay: retained data */
    };
    static const int carryover[2][2] = {
        {0, 0},
        {0, 0},            /* previous sample was valid */
    };
    int output = -1;

    if (fresh && (primary || backup)) {
        if (score < 0 || score > 100)
            output = -1;
        else
            output = score + 1 + adjustment[replay][cycle == 63][score == 37];
    }

    int result = output + carryover[previous_valid][replay];
    previous_valid = (output >= 0);
    return result;
}
