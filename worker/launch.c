// Start only the isolated worker with an explicit environment. No shell or env utility.
#include <unistd.h>
#include <stdlib.h>

int main(int argc, char **argv) {
    char *env[] = {"PATH=/usr/local/bin:/usr/bin:/bin", "LANG=C.UTF-8",
                   "HOME=/work/home", "XDG_CONFIG_HOME=/work/home", NULL};
    char *args[] = {"/usr/local/bin/python3", "-I", "-B", "/opt/worker/main.py", NULL, NULL};
    if (argc > 2) return EXIT_FAILURE;
    if (argc == 2) args[4] = argv[1];
    execve(args[0], args, env);
    return EXIT_FAILURE;
}
