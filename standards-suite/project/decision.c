#include <stdbool.h>

bool ready(bool evidence, bool reviewed, bool open_defect)
{
    return evidence && reviewed && !open_defect;
}
