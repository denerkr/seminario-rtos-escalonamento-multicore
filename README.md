# Escalonamento em RTOS multinúcleo

Material de seminário sobre escalonamento de tarefas de tempo real em
FreeRTOS/ESP32. Inclui documentação teórica, exemplos C ilustrativos e dois
experimentos determinísticos reproduzíveis no simulador online Wokwi.

## Comece por aqui

- [Fundamentos teóricos](docs/TEORIA.md)
- [Mecanismos FreeRTOS/ESP32](docs/FREERTOS_MECANISMOS.md)
- [Boas práticas](docs/BOAS_PRATICAS.md)
- [Exemplos C](examples/README.md)
- [Experimento Wokwi e limitações](examples/wokwi_scheduler/README.md)
- [Inversão de prioridades no Wokwi](examples/wokwi_priority_inversion/README.md)

## Experimento

O primeiro firmware compara tarefas periódicas com e sem afinidade explícita.
O segundo compara a inversão de prioridades com mutex e semáforo binário,
usando tarefas em core único para evidenciar herança de prioridade. Os logs
seriais capturados e CSVs estão em `examples/`. Os resultados são observações
descritivas do simulador; não medem hardware físico, não caracterizam WCET e
não constituem prova de escalonabilidade.

Para validar ou regenerar o resumo a partir do log:

```powershell
python -m pip install -r requirements.txt
python scripts\analyze_rtos_log.py `
  --input examples\wokwi_scheduler\wokwi_serial.log `
  --output-csv examples\wokwi_scheduler\summary.csv `
  --plot examples\wokwi_scheduler\01_wokwi_scheduler_metrics.png
python scripts\analyze_priority_inversion.py `
  --input examples\wokwi_priority_inversion\wokwi_serial.log `
  --output-csv examples\wokwi_priority_inversion\summary.csv `
  --plot examples\wokwi_priority_inversion\02_priority_inheritance.png `
  --timeline-plot examples\wokwi_priority_inversion\03_priority_inversion_timeline.png
```

Para rodar os testes do analisador:

```powershell
python -m unittest discover -s tests -v
```

O analisador exige todos os registros e `END,complete`; não fabrica amostras.
Os resultados numéricos devem ser interpretados junto com as ressalvas do
README do experimento.

Os três exemplos ESP-IDF possuem projetos completos independentes; consulte
[examples/README.md](examples/README.md) para compilar cada um. A compilação
requer um ambiente ESP-IDF ativo e não implica execução em hardware.

## Estrutura

```text
docs/               Teoria, APIs e recomendações
examples/           Exemplos ESP-IDF e projetos/capturas Wokwi
scripts/             Analisadores dos logs seriais
tests/               Testes dos analisadores
```
