# Fundamentos de escalonamento em sistemas de tempo real multi-core

## 1. Modelo de tarefas e deadlines

Uma tarefa periódica ou esporádica pode ser descrita por
`(C_i, T_i, D_i)`: WCET `C_i`, período/mínimo intervalo entre chegadas `T_i`
e deadline relativo `D_i`. Em uma análise de pior caso, `C_i` é um limite
superior de execução sob as condições e custos modelados; média observada ou
uma amostra do simulador não substitui esse limite. O prazo precisa ser
definido pelo sistema; não se deve presumir `D_i = T_i` sem declarar essa
hipótese. A utilização `U_i = C_i/T_i` é uma medida de carga, não uma prova
isolada de escalonabilidade.

Em um único processador, existem resultados exatos e limites suficientes sob
hipóteses específicas. Por exemplo, o limite clássico do Rate Monotonic de
Liu e Layland pressupõe tarefas periódicas independentes, deadlines iguais aos
períodos e escalonamento preemptivo de prioridade fixa. Não se aplica
automaticamente a cargas multi-core ou a tarefas com bloqueios.

## 2. Multi-core: global e particionado

- **Global:** tarefas elegíveis compartilham o conjunto de processadores. O
  escalonador precisa respeitar prioridades e afinidades ao escolher tarefas.
- **Particionado:** cada tarefa é atribuída a um processador; o escalonamento
  local ocorre dentro de cada partição. A atribuição pode reduzir migrações,
  mas pode deixar capacidade ociosa e uma partição sobrecarregada.

Não existe uma regra universal segundo a qual uma estratégia é sempre mais
previsível ou mais rápida. O resultado depende do algoritmo, do modelo de
tarefas, das afinidades, do custo de migração, do compartilhamento de recursos
e da implementação do RTOS. A soma de utilizações abaixo de `m` para `m`
cores é necessária em cenários comuns, mas não suficiente para provar que uma
atribuição ou escalonador atende todos os deadlines.

### Exemplo de atribuição em dois cores

Considere duas tarefas independentes com deadlines iguais aos períodos e
utilização `U_1 = U_2 = 0,6`. A utilização agregada é `1,2`, abaixo da
capacidade idealizada de dois processadores (`m = 2`). Se ambas forem
particionadas no mesmo core, sua utilização local será `1,2`, acima da
capacidade daquele core, enquanto o outro fica ocioso. Se cada tarefa for
atribuída a um core, cada partição terá utilização `0,6` e, nesse modelo
simples de uma tarefa por core, atenderá seu deadline. O exemplo ilustra o
efeito da atribuição, não o *Dhall effect*.

Para uma partição de um único processador com prioridades fixas, uma análise
clássica de tempo de resposta usa

`R_i^(k+1) = C_i + B_i + sum_{j in hp(i)} ceil(R_i^k / T_j) * C_j`.

`B_i` representa o bloqueio máximo por tarefas de menor prioridade. A
recorrência é iterada até convergir ou ultrapassar `D_i`. Esse teste exige
hipóteses declaradas, como tarefas periódicas/esporádicas independentes,
preempção, prioridades fixas, deadlines restritos (`D_i <= T_i`), atribuição
conhecida, WCETs válidos e overheads ignorados ou incluídos em `C_i`/`B_i`.
Não é uma análise global de SMP.

### Exemplo numérico didático

Considere uma partição com exatamente duas tarefas independentes, preemptivas
e de prioridade fixa, sem recursos compartilhados nem bloqueio, com deadlines
iguais aos períodos, sem jitter e sem overhead de escalonador:

| Tarefa | Prioridade | WCET `C` | Período/deadline |
|---|---:|---:|---:|
| `tau_1` | alta | 1 ms | 4 ms |
| `tau_2` | baixa | 2 ms | 8 ms |

Como não há recursos compartilhados, `B_1 = B_2 = 0`. Para `tau_1`,
`R_1 = C_1 = 1 ms <= D_1`. Para `tau_2`:

1. `R_2^(0) = C_2 = 2 ms`.
2. `R_2^(1) = 2 + ceil(2 / 4) * 1 = 3 ms`.
3. `R_2^(2) = 2 + ceil(3 / 4) * 1 = 3 ms`.

A recorrência converge e `R_2 = 3 ms <= D_2 = 8 ms`; portanto, esse modelo
didático atende os deadlines da partição. Os valores são hipóteses
ilustrativas, não medições do Wokwi nem WCETs certificados para um ESP32.

## 3. Dhall effect e limites de escalonabilidade

Dhall e Liu (1978) analisaram escalonamento de tarefas de tempo real em
multiprocessadores e estabeleceram limites pessimistas para certas políticas
de prioridade fixa. O resultado é conhecido na literatura como *Dhall effect*:
em algumas condições, limites de utilização garantidos podem ser muito
pessimistas quando há tarefas de alta utilização. É um resultado analítico
distinto do exemplo de particionamento acima; não significa que uma tarefa
específica necessariamente perde o prazo ao aumentar a frequência do
processador, nem demonstra contenção de memória/cache como causa.

Não há neste seminário uma reprodução numérica do exemplo original de Dhall e
Liu. A análise formal exige declarar algoritmo, conjunto de tarefas,
preempção, deadlines, modelo de processador e custos considerados. Não use a
simulação Wokwi deste repositório como prova ou demonstração dessa anomalia.

## 4. Inversão de prioridades e bloqueio

Inversão ocorre quando uma tarefa de alta prioridade espera por um recurso
retido por uma tarefa de prioridade menor. Uma tarefa intermediária pode
preemptar a tarefa que detém o recurso e prolongar o bloqueio. Um mutex com
herança de prioridade pode limitar alguns casos de inversão, mas não elimina
todo bloqueio, deadlocks ou problemas de protocolo; a política concreta do
RTOS e a duração da seção crítica importam. Uma fila pode evitar o
compartilhamento direto, quando o desenho do sistema permite.

## 5. Afinidade, cache e memória compartilhada

Afinidade restringe em quais cores uma tarefa pode executar. Ela pode reduzir
migrações, mas não garante cache quente, menor jitter ou melhor desempenho.
Tais efeitos dependem da microarquitetura e precisam ser medidos no hardware e
na carga relevantes. Em particular, os resultados deste projeto no Wokwi não
medem caches, tráfego de barramento ou WCET de um ESP32 físico.

## Referências

- Dhall, S. K.; Liu, C. L. *On a Real-time Scheduling Problem*. Operations
  Research, 26(1), 127–140, 1978. DOI: 10.1287/opre.26.1.127.
- Liu, C. L.; Layland, J. W. *Scheduling Algorithms for Multiprogramming in a
  Hard-Real-Time Environment*. Journal of the ACM, 20(1), 46–61, 1973.
- Davis, R. I.; Burns, A. *A Survey of Hard Real-Time Scheduling for
  Multiprocessor Systems*. ACM Computing Surveys, 43(4), 35:1–35:44, 2011.
  DOI: 10.1145/1978802.1978814.
