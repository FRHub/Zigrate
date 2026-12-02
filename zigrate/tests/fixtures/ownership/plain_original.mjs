// A user-defined name that merely ends in __original, with no zig-anything marker: not owned by any tool.
export function config__original() { return 1; }
export function config() { return config__original(); }
