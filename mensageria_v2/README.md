# Atividade individual 2 — Mensageria (Rota Vital)

Infraestrutura de Software · ADS · CESAR School · 2026.2  
Aluna: **Bruna Ferreira Tiburtino**

## Caminho escolhido

**Caminho A — ElasticMQ local**, usando Docker e a API compatível com Amazon SQS. Não é necessária conta AWS nem cartão.

## Pré-requisitos

- Docker Desktop instalado e em execução.
- Python 3.12 ou superior.
- Dependência Python: `pip install -r requirements.txt`.

## Como executar no Windows

Abra terminais separados na pasta deste projeto.

1. Inicie o ElasticMQ e deixe o terminal aberto:

   ```powershell
   docker run --rm -p 9324:9324 softwaremill/elasticmq-native
   ```

2. Em outro terminal, instale a dependência e crie a fila:

   ```powershell
   python -m pip install -r requirements.txt
   python criar_fila.py
   ```

   A fila `guias` é criada com visibility timeout de 15 segundos. Para experimentar a DLQ opcional:

   ```powershell
   python criar_fila.py --dlq
   ```

   O script `criar_fila.sh` também está disponível para Git Bash/WSL e requer AWS CLI v2.

3. Inicie um consumidor:

   ```powershell
   python consumidor.py
   ```

4. Em outro terminal, publique os 20 pedidos válidos e o pedido inválido:

   ```powershell
   python produtor.py
   ```

   O consumidor imprime a guia gerada e apaga a mensagem somente após processá-la. O pedido sem `requisicaoId` falha, não é apagado e volta a ficar disponível depois do timeout. `ApproximateReceiveCount` é mostrado na saída de falha.

5. Para observar a divisão entre consumidores, use uma fila vazia e inicie `python consumidor.py` em **dois** terminais antes de rodar o produtor novamente. Cada saída inclui o PID do processo. O SQS Standard não promete divisão equilibrada nem ordem estrita.

Para repetir o experimento do zero, interrompa os consumidores e o container ElasticMQ; como o container foi iniciado com `--rm`, a fila local será descartada. Inicie-o novamente, recrie a fila e repita os passos.

### DLQ opcional

Com `python criar_fila.py --dlq`, é criada a fila `guias-dlq` e mensagens que falharem três recebimentos são redirecionadas para ela. Para inspecionar a fila, use um cliente SQS apontado para `http://localhost:9324` ou a AWS CLI configurada para esse endpoint.

## Observações da execução

Resultados observados nesta execução; as capturas de tela correspondentes estão em `evidencias/`.

- **Um consumidor:** o PID `11968` imprimiu as 20 guias, de `G-R-001` a `G-R-020`. O pedido sem `requisicaoId` não foi apagado e voltou a ser entregue, com `ApproximateReceiveCount` 1, 2 e 3 no print 04; mais tarde a contagem seguiu subindo (7 a 11 nos prints 05b e 05).
- **Dois consumidores:** o PID `24692` processou 10 pedidos (`R-001`, `R-003`, ..., `R-019`, os ímpares) e o PID `30084` processou os outros 10 (`R-002`, `R-004`, ..., `R-020`, os pares). A mensagem inválida, que não era apagada, continuou voltando e foi recebida pelos dois consumidores, e o produtor, na segunda rodada, enviou outra inválida, que aparece com contagem 1. Como não imprimi horário nas saídas, não consigo confirmar a ordem global; a fila Standard não a garante.
- **DLQ:** não testada.

## Perguntas

### 1. Por que apagar só depois de processar? O que aconteceria se apagasse antes?

No SQS, receber uma mensagem não a remove da fila: ela só fica invisível durante o visibility timeout (15 s). Quem de fato a remove é o `delete_message`, que funciona como a confirmação de que o trabalho terminou. Por isso, no `consumidor.py`, o `delete_message` vem logo depois de `processar(...)`, dentro do `try`: se `processar` lançar exceção, o delete nunca roda e a mensagem volta à fila depois dos 15 s. Foi exatamente o que aconteceu com o pedido sem `requisicaoId`.

Se eu apagasse antes de processar, qualquer falha no meio (exceção, queda do processo, falta de energia) faria a mensagem sumir sem que a guia fosse emitida, e ninguém saberia que aquele pedido ficou pendente. No Rota Vital, isso significaria uma requisição de transporte perdida em silêncio. Apagar depois troca esse risco por outro, mais fácil de tratar: a mesma mensagem pode ser processada mais de uma vez (ver pergunta 3).

### 2. Como as mensagens se dividiram entre dois consumidores? A ordem foi mantida?

**O que observei:** o PID `24692` processou 10 pedidos (`R-001`, `R-003`, `R-005`, ..., `R-019`) e o PID `30084` processou os outros 10 (`R-002`, `R-004`, ..., `R-020`). Ou seja, a fila foi entregando os pedidos alternadamente aos dois consumidores, e neste teste a divisão saiu igual (10 e 10). Isso é o que aconteceu nesta execução, não uma promessa do SQS: ele não garante divisão equilibrada, e outra rodada poderia dividir de forma diferente. O efeito prático é o que a atividade queria mostrar: dois consumidores dividem o trabalho, e cada pedido foi processado por apenas um deles.

**Sobre a ordem:** dentro de cada consumidor, as guias saíram em ordem crescente. Mas não posso afirmar que a ordem *global* foi mantida, porque cada terminal mostra só o PID e não o horário, então não sei qual guia foi realmente impressa primeiro. Para provar isso, eu precisaria incluir um timestamp no `print`. A documentação do SQS diz que as filas Standard oferecem ordenação *best-effort*: normalmente as mensagens saem perto da ordem de envio, mas isso não é garantido. Quando a ordem estrita é necessária, o SQS oferece filas FIFO. No Rota Vital, a ordem entre requisições de hospitais diferentes provavelmente não importa, então a fila Standard serve.

### 3. O que a entrega pelo menos uma vez exige do consumidor? Como torná-lo idempotente?

"Pelo menos uma vez" significa que a mesma mensagem pode ser entregue duas ou mais vezes, por exemplo se o consumidor processa mas cai antes do `delete_message`, ou se o processamento demora mais que o visibility timeout e a mensagem reaparece para outro consumidor. Isso exige que o consumidor seja **idempotente**: processar o mesmo pedido duas vezes deve ter o mesmo resultado que processar uma vez (uma única guia por requisição, e não duas).

Eu faria assim: usaria o `requisicaoId` como chave de idempotência e guardaria em um armazenamento durável (um banco, por exemplo) as requisições já concluídas, com restrição de unicidade nessa chave. O fluxo seria: (1) receber a mensagem; (2) tentar registrar o `requisicaoId` de forma atômica (insert com chave única ou escrita condicional); (3) se já existia, é duplicata: apenas apagar a mensagem, sem gerar outra guia; (4) se é novo, emitir a guia e então apagar a mensagem. O ideal é gravar a guia e o registro na mesma transação, para não ficar uma sem a outra. Neste exercício **não implementei** esse armazenamento: o nome determinístico `G-<requisicaoId>` ajuda a reconhecer que se trata da mesma guia, mas sozinho não impede que outros efeitos (como notificar o hospital) sejam repetidos.

### 4. Explique o visibility timeout observado e a função da DLQ.

Quando um consumidor recebe uma mensagem, a fila não a apaga: ela fica invisível para os outros por 15 segundos (o log do ElasticMQ confirma `MillisVisibilityTimeout(15000)` na criação da fila). Se o consumidor a apagar nesse intervalo, acabou. Se não apagar, passado o tempo ela volta a ficar visível e é entregue de novo. Foi o que vi com o pedido sem `requisicaoId`: ele falha na validação, o consumidor não apaga, e ele reaparece com `ApproximateReceiveCount` maior (1, 2 e 3 no print 04, e depois 7 a 11). Nos prints 05b e 05 dá para ver que a contagem continua subindo mesmo quando a mensagem passa de um consumidor para o outro: ela é uma propriedade da mensagem, não do consumidor. Como o erro é de dados, e não passageiro, esse pedido nunca vai ser processado com sucesso e se repetiria para sempre.

A DLQ (fila de mensagens mortas) resolve isso: ela recebe as mensagens que passaram do `maxReceiveCount` (aqui, 3 recebimentos sem sucesso). Assim a mensagem "venenosa" sai da fila principal, deixa de consumir tentativas dos consumidores e fica guardada para alguém analisar ou corrigir depois, sem ser perdida. Vale configurar um alarme sobre a DLQ para que alguém seja avisado. O `criar_fila.py --dlq` prepara esse cenário, mas **não o testei** nesta execução.

### 5. No Rota Vital, qual a diferença entre emissão síncrona e por fila?

**Síncrono:** o hospital chama o serviço de guias e espera a resposta. O lado bom é a simplicidade e o retorno imediato (o hospital sabe na hora se a guia foi emitida e qual é). O lado ruim é o acoplamento: se o serviço estiver lento ou fora do ar, o hospital fica travado ou recebe erro, e um pico de requisições vai direto para o serviço, que pode cair.

**Assíncrono com fila:** o hospital só publica o pedido e segue com o trabalho. Ganha-se desacoplamento (hospital e serviço de guias não precisam estar no ar ao mesmo tempo), absorção de picos (a fila acumula e os consumidores processam no seu ritmo), tolerância a falhas (pedidos que falham são reentregues, e os que nunca funcionam vão para a DLQ) e escalabilidade (basta adicionar consumidores, como vi com os dois PIDs). Perde-se o resultado imediato: o hospital precisa consultar depois o status da guia ou receber uma notificação. Também surgem consistência eventual, a possibilidade de duplicatas e de ordem diferente (por isso a idempotência), além de mais coisas para operar e monitorar (fila, DLQ, consumidores).

Para o Rota Vital, o assíncrono parece mais adequado para absorver picos e não perder requisições, desde que o hospital tenha uma forma de acompanhar o status da guia. Se algum passo exigir resposta imediata para a pessoa na tela, esse trecho pode continuar síncrono.

## Evidências e vídeo

Capturas de tela do terminal do VS Code, em `evidencias/`:

- `01-elasticmq-no-ar.png`: ElasticMQ 1.7.1 iniciado no Terminal 1, com o servidor SQS na porta 9324.
- `02-criar-fila.png`: `python criar_fila.py` mostrando `Visibility timeout: 15 segundos`; no log do ElasticMQ, a criação da fila `guias` com `MillisVisibilityTimeout(15000)`.
- `03-um-consumidor-20-guias.png`: o produtor enviando 21 mensagens e o consumidor (PID `11968`) gerando as guias `G-R-001` a `G-R-020`.
- `04-mensagem-invalida-voltando.png`: a mensagem sem `requisicaoId` falhando e voltando, com `ApproximateReceiveCount` 1, 2 e 3.
- `05-dois-consumidores-pids.png`: dois consumidores (PIDs `24692` e `30084`) dividindo as 20 guias, mais a inválida voltando com contagem 7 a 11.
- `05b-invalida-entre-consumidores.png`: a mesma mensagem inválida (contagem 7, 8 e 9) sendo recebida por consumidores diferentes. O `KeyboardInterrupt` que aparece é só o `Ctrl+C` que usei para parar o consumidor antes de reiniciá-lo.

A DLQ opcional não foi testada, por isso não há evidência dela.

**Vídeo:** [(https://youtu.be/JPnBEsoNlrY)]

## Uso de IA

- **Ferramentas:** Copilot no VS Code (assistente de IA usando Copilot SDK) e Claude (Anthropic, chat).
- **Finalidade:** Copilot: auxiliar na criação do script Python que configura a fila e na organização do README. Claude: gerar a estrutura inicial do projeto (`consumidor.py`, `produtor.py`, `criar_fila.sh`, rascunho do README), o passo a passo para rodar no VS Code e revisar/melhorar o texto das respostas.
- **Como validei:** revisei o código, executei `python -m compileall .` e rodei o experimento no ElasticMQ local: 20 guias processadas, reentregas da mensagem inválida e processamento dividido entre dois consumidores. As saídas reais foram salvas em `evidencias/`. Li e conferi as respostas contra o que observei na execução e contra a documentação do SQS.
