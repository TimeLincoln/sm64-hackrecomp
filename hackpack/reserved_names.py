"""Function names the recompiled game must not define: the host C library (C11/C17 + POSIX + common extensions)
and names the runtime or its toolchains use. A fixed list, not the build machine's libc, so a package gets the same
C names on Windows, macOS and Linux. Game functions with these names are renamed (see symbols.c_names)."""
RESERVED = set('''
abort abs acos acosf acosh acoshf acoshl acosl aligned_alloc asin asinf asinh asinhf asinhl asinl assert atan atan2
atan2f atan2l atanf atanh atanhf atanhl atanl atexit atof atoi atol atoll bcmp bcopy bsearch btowc bzero cabs cacos
calloc cbrt cbrtf cbrtl ceil ceilf ceill clearerr clock close copysign copysignf copysignl cos cosf cosh coshf coshl
cosl ctime difftime div drand48 dup dup2 erf erfc erfcf erff exit _exit exp exp2 exp2f expf expm1 expm1f expl fabs
fabsf fabsl fclose fdim fdimf feclearexcept fegetenv fegetround feof ferror fesetenv fesetround fetestexcept fflush
ffs fgetc fgetpos fgets floor floorf floorl fma fmaf fmax fmaxf fmin fminf fmod fmodf fmodl fopen fork fprintf fputc
fputs fread free freopen frexp frexpf fscanf fseek fsetpos fstat ftell fwrite getc getchar getenv getpid gets
gettimeofday gmtime hypot hypotf ilogb ilogbf index isalnum isalpha isascii isblank iscntrl isdigit isgraph islower
isprint ispunct isspace isupper isxdigit kill labs ldexp ldexpf ldexpl ldiv lgamma lgammaf llabs lldiv llrint llrintf
llround llroundf localtime log log10 log10f log1p log1pf log2 log2f logb logbf logf logl longjmp lrand48 lrint lrintf
lround lroundf lseek main malloc mblen mbstowcs mbtowc memccpy memchr memcmp memcpy memmem memmove mempcpy memrchr
memset mkdir mktime modf modff modfl nan nanf nearbyint nearbyintf nextafter nextafterf open perror pow powf powl
printf putc putchar puts qsort raise rand rand_r read realloc remainder remainderf remove remquo rename rewind rindex
rint rintf rmdir round roundf roundl scalbln scalbn scalbnf scanf setbuf setjmp setvbuf signal sin sincos sincosf sinf
sinh sinhf sinhl sinl sleep snprintf sprintf sqrt sqrtf sqrtl srand srand48 sscanf stat stpcpy strcasecmp strcat
strchr strcmp strcoll strcpy strcspn strdup strerror strftime strlen strncasecmp strncat strncmp strncpy strndup
strnlen strpbrk strrchr strspn strstr strtod strtof strtok strtok_r strtol strtold strtoll strtoul strtoull strxfrm
system tan tanf tanh tanhf tanhl tanl tgamma tgammaf time tmpfile tmpnam tolower toupper trunc truncf truncl ungetc
unlink usleep vfprintf vprintf vsnprintf vsprintf wait write
WinMain DllMain _start _init _fini
'''.split())
