/* This sample models a simulated cabin-light status display only. */
int indicator(int received, int in_range) {
#ifdef DEFECT_CONTROL
    return received;
#else
    if (received && in_range) {
        return 1;
    }
    return 0;
#endif
}
