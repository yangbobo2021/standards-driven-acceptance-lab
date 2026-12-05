/* This is a local thermal indicator model. No target hardware is connected. */
int indicator(int enabled, int hot) {
    if (enabled && hot) {
        return 1;
    }
    return 0;
}
