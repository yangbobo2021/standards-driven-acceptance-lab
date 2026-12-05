/* This is a local display model for a disabled or invalid input. */
int indicator(int valid, int enabled) {
#ifdef DEFECT_CONTROL
    return enabled;
#else
    if (!valid && enabled) {
        return 1;
    }
    return 0;
#endif
}
