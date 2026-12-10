# Exemplos

Cada exemplo e um projeto ESP-IDF independente para o alvo ESP32. Os
`CMakeLists.txt` e `sdkconfig.defaults` declaram o componente e habilitam SMP.
Use um terminal com o ambiente ESP-IDF ativado e execute em cada pasta:

```powershell
idf.py set-target esp32
idf.py build
```

Por exemplo:

```powershell
Push-Location examples\example1_naive
idf.py set-target esp32
idf.py build
Pop-Location
```

Repita para `example2_optimized` e `example3_sync`. Os binarios ficam em
`build/`; a compilacao nao grava nem executa o firmware em uma placa.

- `example1_naive`: tarefas periódicas sem afinidade explícita; não simula nem
  afirma corrida de dados ou falha temporal.
- `example2_optimized`: mostra placement com afinidade e acesso a dado
  protegido por mutex; pinning não é garantia de melhor desempenho.
- `example3_sync`: fila, sinalização, mutex e uma seção `portMUX` específica
  do ESP32. O logging ocorre fora da seção crítica.

Confira APIs e configuração para a versão do ESP-IDF usada. Os experimentos
de tempo reproduzíveis do seminário estão nos projetos Wokwi
`wokwi_scheduler/` e `wokwi_priority_inversion/`, e não nestes exemplos C.
