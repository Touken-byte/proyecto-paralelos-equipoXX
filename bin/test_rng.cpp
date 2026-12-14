#include <cstdio>
#include "fire_common.h"
int main() {
    double a = rng_celda(42, 7, 1000), b = rng_celda(42, 7, 1000);
    printf("Misma entrada, misma salida: %.12f == %.12f -> %s\n", a, b, a == b ? "OK" : "FALLO");
    printf("Otra celda: %.12f\n", rng_celda(42, 7, 1001));
    printf("Otro paso : %.12f\n", rng_celda(42, 8, 1000));
    double s = 0; int M = 4000000;
    for (int i = 0; i < M; i++) s += rng_celda(42, 0, i);
    printf("Media de %d muestras: %.5f (esperado ~0.5)\n", M, s / M);
    return 0;
}
