#include <mach-o/dyld.h>
#include <limits.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv) {
    char path[PATH_MAX];
    uint32_t size = sizeof(path);
    if (_NSGetExecutablePath(path, &size) != 0) return 1;
    char *name = strrchr(path, '/');
    if (!name) return 1;
    *name = '\0';
    if (chdir(path) || chdir("../Resources")) return 1;
    char *python = realpath("runtime/bin/python3", NULL);
    char *start = realpath("launcher/mac_start.py", NULL);
    if (!python || !start) return 1;
    char *mode = argc == 2 && !strcmp(argv[1], "--smoke-test") ? argv[1] : NULL;
    execl(python, python, "-I", "-B", start, mode, (char *)NULL);
    perror("Herps Launcher");
    return 1;
}
