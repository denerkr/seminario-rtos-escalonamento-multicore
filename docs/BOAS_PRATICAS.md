# Boas práticas para escalonamento multi-core em tempo real

## 1. Construa uma análise antes de fixar tarefas

Para cada tarefa, documente período ou intervalo mínimo entre chegadas,
deadline relativo, WCET medido/estimado, prioridade, bloqueios, afinidade e
recursos usados. Considere tarefas de sistema e interrupções. Utilização é
uma verificação inicial, não um certificado de escalonabilidade; use uma
análise compatível com o algoritmo e as hipóteses reais.

Não recomende pinning para toda tarefa crítica por padrão. Primeiro meça e
analise a carga por core e o efeito de migração. Afinidade não garante cache
quente nem deadline; uma má atribuição pode reduzir paralelismo e aumentar
contenção.

## 2. Acesso compartilhado e bloqueios

- Prefira enviar cópias de dados por filas quando isso simplificar a
  propriedade do estado.
- Proteja os dados partilhados com mutex ou primitivas apropriadas à plataforma.
- `volatile` não torna operações atômicas e não estabelece sincronização entre
  tarefas.
- Mantenha seções críticas curtas. Não faça logging, I/O, espera ou chamadas
  bloqueantes enquanto um spinlock/portMUX estiver retido.
- Analise ordem de aquisição dos locks, timeouts e caminhos de erro para
  detectar deadlocks e bloqueio não limitado.
- Herança de prioridade de um mutex pode reduzir inversão em certas condições,
  mas não elimina bloqueio nem substitui análise de tempo.

## 3. Medição e validação

Registre timestamps de liberação, início e término com resolução e unidade
declaradas. Defina deadline miss e jitter precisamente, mantenha os dados
brutos e repita as execuções. Separe resultados de simulação, medições em
hardware e garantias analíticas.

O experimento Wokwi em `examples/wokwi_scheduler/` compara placement sem
afinidade e pinado na mesma carga periódica. Seus números são observações
descritivas do simulador, não benchmark do ESP32 físico ou prova formal.
Consulte o README do experimento para limites, comandos de análise e log
reproduzível.
