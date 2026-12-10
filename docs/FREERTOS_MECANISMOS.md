# Mecanismos do FreeRTOS no ESP32

## 1. Declare a plataforma e a versão

ESP-IDF e Arduino-ESP32 integram o FreeRTOS, mas não são intercambiáveis em
configuração, APIs disponíveis, configuração de cores e comportamento padrão
de tarefas. Registre a versão exata do framework, alvo e configuração do
projeto antes de descrever ou reproduzir um resultado. Não copie opções de
`sdkconfig` de uma versão para outra sem conferir a documentação daquela
versão.

No ESP-IDF, a opção `CONFIG_FREERTOS_UNICORE` controla a execução em um ou
múltiplos cores nos alvos compatíveis. No ESP-IDF 5.5.5 para ESP32, o FreeRTOS
SMP é preemptivo, usa prioridades fixas e time slicing. Cada core seleciona a
tarefa pronta de maior prioridade compatível com sua afinidade que não esteja
executando no outro core. Portanto, as duas tarefas de maior prioridade do
sistema não necessariamente executam simultaneamente: afinidade pode fazer
uma tarefa de prioridade menor, elegível no outro core, executar enquanto
outra aguarda. Confira a documentação da versão e a configuração do projeto.

## 2. Criação e afinidade de tarefas

`xTaskCreate` cria uma tarefa sem especificar diretamente um core na API
FreeRTOS genérica. APIs específicas de plataforma, como
`xTaskCreatePinnedToCore`, permitem informar a afinidade. A interpretação de
`tskNO_AFFINITY` e o comportamento da criação sem afinidade dependem da
plataforma. No ESP-IDF 5.5.5, `xTaskCreate` equivale a criar a tarefa com
`tskNO_AFFINITY`; ela pode executar em qualquer core compatível, mas isso não
garante migração nem balanceamento de carga.

```c
TaskHandle_t task = NULL;
BaseType_t result = xTaskCreatePinnedToCore(
    task_function, "control", 4096, NULL, 5, &task, 0);

if (result != pdPASS) {
    /* Reportar falha de criação; não iniciar assumindo sucesso. */
}
```

Afinidade é uma restrição de escalonamento, não uma otimização garantida.
Avalie carga por core, tarefas de sistema, prioridades, migração e recursos
compartilhados. Não atribua automaticamente ao Core 0 ou ao Core 1 um papel
fixo de protocolo/aplicação sem verificar o alvo e a configuração.

Para tarefas periódicas, `vTaskDelayUntil` (ou a API equivalente da versão)
mantém liberações em uma base temporal periódica melhor que atrasar a partir
do término do trabalho. Isso, por si só, não prova atendimento de deadlines.

## 3. Escolha do mecanismo de sincronização

- **Fila:** transferência de dados e sincronização produtor-consumidor; trate
  explicitamente fila cheia, timeout e política de descarte.
- **Semáforo binário/de contagem:** sinalização ou contagem de eventos; não é
  um mutex de propriedade.
- **Mutex:** exclusão mútua entre tarefas. A implementação FreeRTOS de mutex
  oferece herança de prioridade, mas isso não elimina todos os bloqueios ou
  deadlocks. Verifique o retorno de `xSemaphoreTake` antes de acessar o dado e
  libere o mutex em todos os caminhos apropriados.
- **Seção crítica/portMUX:** primitiva dependente da porta para seções muito
  curtas e não bloqueantes. Não chame logging, I/O, aloque memória ou espere
  dentro da seção. Não use `volatile` como substituto de sincronização.

```c
if (xSemaphoreTake(data_mutex, pdMS_TO_TICKS(20)) == pdTRUE) {
    shared_value++;
    xSemaphoreGive(data_mutex);
} else {
    /* Tratar explicitamente o timeout. */
}
```

Crie primitivas antes de iniciar tarefas consumidoras e confira todos os
retornos. `portENTER_CRITICAL`/`portEXIT_CRITICAL` e os tipos `portMUX_TYPE`
são específicos da plataforma; consulte a documentação do ESP-IDF para a
porta ESP32 escolhida.

## Referências de API

- FreeRTOS Kernel: <https://www.freertos.org/Documentation/RTOS_book.html>
- ESP-IDF FreeRTOS 5.5.5: <https://docs.espressif.com/projects/esp-idf/en/v5.5.5/esp32/api-reference/system/freertos_idf.html>
- Experimento deste repositório: `examples/wokwi_scheduler/README.md`
