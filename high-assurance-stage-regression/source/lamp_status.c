/* This simulator returns a display value. It does not command vehicle hardware. */
int indicator(int valid, int fresh) {
#ifdef DEFECT_CONTROL
    return valid;
#else
    if (valid && fresh) {
        return 1;
    }
    return 0;
#endif
}
