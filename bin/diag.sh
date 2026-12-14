cd /home/mpiuser/proyecto
F='-std=c++17 -O2 -fopenmp -I src/common'
sed 's/schedule(runtime)/schedule(static)/' src/parallel/fire_omp.cpp > bin/omp_static.cpp
sed 's/collapse(2) schedule(runtime)/schedule(static)/' src/parallel/fire_omp.cpp > bin/omp_filas.cpp
g++ $F bin/omp_static.cpp -o bin/omp_static
g++ $F bin/omp_filas.cpp -o bin/omp_filas
for b in fire_seq fire_omp omp_static omp_filas; do
  echo "== $b"
  for r in 1 2 3; do
    if [ $b = fire_seq ]; then ./bin/$b --mapa data/maps/map_512.bin --pasos 50 | grep Tiempo
    else ./bin/$b --mapa data/maps/map_512.bin --pasos 50 --hilos 1 | grep Tiempo; fi
  done
done
