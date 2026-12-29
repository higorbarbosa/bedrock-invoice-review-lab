# Hands-on | Processamento inteligente de documentos com Amazon Bedrock Data Automation e AWS Step Functions

[English](README.md)

Um fornecedor coloca o número do pedido no cabeçalho do PDF. Outro inclui a referência em uma tabela. Às vezes, o documento chega sem essa informação. Como preencher o campo `purchase_order` da aplicação em cada um desses casos e identificar os documentos que precisam de revisão?

## O que é o Amazon Bedrock Data Automation?

O **Amazon Bedrock Data Automation (BDA)** usa IA generativa para extrair informações de documentos, imagens, áudios e vídeos. Em um PDF, a **saída padrão** pode trazer o texto e a estrutura das tabelas. Isso já ajuda se você quiser indexar o documento para pesquisa. Mas e se, entre tantos números na página, a sua aplicação precisar apenas do total a pagar depois dos descontos?

![Um blueprint do BDA orienta a extração de dados de um PDF, uma imagem ou uma gravação de áudio para um arquivo JSON.](images/bedrock-data-automation.png)

Com a **saída personalizada**, você descreve os campos que deseja receber em um **blueprint**. Cada campo tem um nome, um tipo de dado e uma instrução de extração. No [blueprint SupplierInvoice](lab.py), por exemplo, definimos `purchase_order` como texto e pedimos ao BDA que deixe o campo vazio se a referência estiver ausente. Assim, a aplicação consegue encaminhar o documento incompleto para revisão.

O **projeto** reúne as configurações de saída e o blueprint. Neste lab, uma função Lambda inicia uma tarefa assíncrona e informa o identificador do projeto (ARN) e os caminhos de entrada e saída no Amazon S3. Quando o processamento termina, a aplicação lê os campos extraídos em `inference_result`, no arquivo JSON.

## Conhecendo a aplicação de conferência de faturas

A equipe de contas a pagar de uma rede de supermercados precisa conferir cada fatura com o pedido de compra correspondente. A aplicação que vamos montar faz essa comparação e separa as divergências para uma pessoa revisar.

Um fornecedor cobrou R$ 4.850 pelo conserto de uma geladeira. A loja autorizou R$ 4.580. Mesmo que o Bedrock Data Automation leia cada algarismo corretamente, só a comparação com o pedido revela os R$ 270 a mais.

Você vai acompanhar o caso no Step Functions, rejeitar a diferença e completar o número de pedido de outra fatura. Depois, vai reenviar uma fatura válida com outro nome e conferir se o ERP simulado registrou a compra uma única vez.

**Tempo** 35 a 55 minutos, incluindo a limpeza · **Região** Leste dos EUA (Norte da Virgínia), `us-east-1` · **Nível** Intermediário

**Custo estimado** Reserve de US$ 0,20 a US$ 1 para uma execução curta com quatro páginas fictícias e limpeza logo após o teste. Na [tabela de preços do Bedrock](https://aws.amazon.com/bedrock/pricing/), a saída personalizada para documentos com até 30 campos custa US$ 0,040 por página. As quatro páginas somam US$ 0,16 nessa modalidade. Acrescente as requisições, o armazenamento, os logs, o processamento e as transições de estado. Estimativa para a Virgínia em dezembro de 2026. Repetições, tributos e tempo de retenção afetam o valor. O código não impõe um teto de gastos.

[Infraestrutura e limpeza](lab.py) · [Extração e lançamento](code/worker.py) · [Máquina de estados](code/flow.py) · [Regras](code/rules.py) · [Guia do código](code/README.md)

## Arquitetura orientada a eventos com Amazon S3, EventBridge e Step Functions Standard

![Envio de uma fatura ao S3, extração no Bedrock, conferência do pedido e revisão com retorno ao Step Functions antes do lançamento no DynamoDB.](images/architecture-pt.png)

*O caminho do PDF até o lançamento em dez etapas. Os dois ícones do S3 representam o mesmo bucket privado. [Diagrama AWS editável](architecture/invoice-pt.svg).*

1. **Envio.** No CloudShell, você faz o papel do fornecedor. O script envia um PDF por vez para o prefixo `inbox/`.
2. **Filtro.** O S3 entrega os eventos ao Amazon EventBridge. A regra seleciona os objetos criados nesse bucket com o prefixo de entrada.
3. **Início.** O EventBridge assume uma função IAM que permite iniciar a máquina de estados do lab. Só a chave do objeto segue na entrada. O Step Functions usa outro papel para chamar o AWS Lambda.
4. **Orquestração.** O Step Functions pede a extração, espera dez segundos e consulta o andamento. A função Lambda encerra a cada chamada e o fluxo mantém o estado entre as consultas.
5. **Extração.** A função Lambda chama `InvokeDataAutomationAsync` e recebe o `invocationArn`. Nas chamadas seguintes, usa esse identificador para consultar o andamento com `GetDataAutomationStatus`.
6. **Armazenamento.** O BDA grava os metadados, a saída padrão e a saída personalizada em `results/`. Esses objetos ficam fora do filtro do EventBridge.
7. **Leitura.** O Lambda usa a localização devolvida pelo serviço para abrir o JSON da fatura e separar os valores extraídos dos respectivos indicadores de confiança.
8. **Conferência.** O Lambda busca o pedido no DynamoDB. O Step Functions escolhe o caminho da fatura. A mesma tabela guarda os pedidos, as revisões, a auditoria e os lançamentos do ERP fictício.
9. **Revisão.** Se houver uma pendência, o Lambda guarda o token da tarefa em um item privado e envia o motivo ao Amazon SNS. O tópico fica sem assinantes. Você identifica os casos pendentes no histórico das execuções.
10. **Retorno.** Como analista, você envia a decisão pelo CloudShell. O Step Functions retoma a execução. Antes de lançar, o Lambda confere o pedido novamente e tenta gravar a fatura com uma condição que evita duplicidade.

<details>
<summary>Versão em texto da arquitetura</summary>

```mermaid
flowchart LR
  U[CloudShell] --> S[S3 inbox] --> E[EventBridge] --> F[Step Functions Standard]
  F --> L[Lambda] --> B[Bedrock Data Automation]
  B --> R[S3 results] --> L
  L --> D[(DynamoDB)]
  F -->|Exceção| H[Revisão humana via Lambda]
  H --> N[Amazon SNS]
  H -->|Salvar token| D
  U -->|Consultar token| D
  U -->|SendTaskSuccess| F
```

</details>

## Pré-requisitos

- [ ] Entre em uma conta de laboratório na região **US East (N. Virginia)**. Confirme qual conta está selecionada antes de criar os recursos.
- [ ] Use uma função autorizada a abrir o CloudShell, criar os recursos do diagrama, criar grupos de logs, gerenciar as permissões dos papéis temporários e conceder `iam:PassRole` para os três serviços. Para revisar, você precisa acessar a tabela e executar `states:SendTaskSuccess`. A verificação final consulta os serviços e os papéis criados.
- [ ] Confira se a conta permite criar projetos e blueprints de documentos no BDA e usar o perfil de processamento dos EUA. Consulte a cota de tarefas simultâneas. Vamos enviar três documentos em sequência. Use somente os exemplos fictícios.
- [ ] Tenha espaço no diretório pessoal do CloudShell, Git, Python 3.10 ou mais recente e uma versão atual do boto3. Configure um alerta de orçamento. Restrinja o acesso aos tokens de revisão.

**Permissões e dados.** O lab simula os dois papéis na mesma sessão. Para conhecer a separação de funções, os limites da auditoria e o tratamento de tokens, leia o [guia do código](code/README.md#limites-do-exercício). Use uma conta dedicada. O perfil dos EUA pode processar documentos em outras regiões dos EUA.

## 1. Prepare o AWS CloudShell

#### Conhecendo a estrutura do projeto

📂 **bedrock-invoice-review-lab/**<br>
├─ 📄 [`code/documents.py`](code/documents.py) — gera faturas de exemplo<br>
├─ 📄 [`code/rules.py`](code/rules.py) — confere valores<br>
└─ 📄 [`code/flow.py`](code/flow.py) — define a revisão

☁️ **O que vamos criar na AWS?**

A implantação começa com `lab.py setup`. O S3 guarda as faturas. O lab configura o Bedrock Data Automation para extração, Step Functions e Lambda para validação e o DynamoDB para os registros.

No console da AWS, selecione **N. Virginia** no canto superior direito e clique em **CloudShell** na barra de navegação. Use o ambiente padrão com diretório pessoal persistente. Em **Preferences**, aumente a fonte se precisar. O terminal utiliza a sessão da conta em que você entrou.

Se o CloudShell for a sua primeira experiência com a AWS, clique em **Sign in to the Console**, selecione a conta de testes e o papel do laboratório. Na primeira abertura do terminal, feche a mensagem de boas-vindas e aguarde o prompt. No teste, usei fonte **Large**. O terminal e os PDFs usam inglês nas duas versões do guia.

```bash
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
aws --version
python3 --version
echo "$AWS_REGION"
```

![Confira a região e as ferramentas disponíveis no CloudShell.](images/01-region.png)

*Confira a região e as ferramentas disponíveis no CloudShell.*

Crie uma pasta exclusiva para esta execução. Rode os comandos a partir da raiz do repositório e mantenha a aba aberta. Se a sessão cair, volte para a mesma pasta. O arquivo local `.invoice.json` guarda o inventário necessário para remover os recursos.

```bash
LAB_DIR="invoice-$(date +%s)"
git clone https://github.com/higorbarbosa/bedrock-invoice-review-lab.git "$LAB_DIR"
cd "$LAB_DIR"
ls -1
```

Confira se a listagem inclui `code`. Se faltar, confira a pasta com `pwd` antes de continuar.

```bash
python3 -m unittest discover -s tests -v
python3 -c "import boto3; print(boto3.__version__)"
```

Se o Python reclamar que falta o SDK ou que uma operação do Data Automation é desconhecida, execute `python3 -m pip install --user --upgrade boto3` no ambiente padrão. Consulte o [guia do CloudShell](https://docs.aws.amazon.com/cloudshell/latest/userguide/welcome.html) se precisar conferir o ambiente.

## 2. Defina os campos e cadastre os pedidos

Use apenas dados sintéticos. O nome do bucket é exclusivo para cada execução. Se o comando de implantação parar no meio, use a etapa 9. O inventário registra os recursos à medida que cada serviço responde.

```bash
python3 lab.py setup
```

Anote o nome que começa com `bill-`. Use esse nome nos filtros do console. O comando cria um bucket com bloqueio de acesso público, define um blueprint para documentos e o associa a um projeto ativo. Abra o [código da configuração](lab.py) e procure as instruções de extração. O fornecedor identifica quem está cobrando. O número da fatura identifica a cobrança. Já o pedido informa qual compra originou a despesa. Se esse último dado faltar, o campo deve ficar em branco. Adivinhar o pedido pelo número da fatura esconderia a pendência.

```bash
python3 lab.py deploy
python3 lab.py info
```

O segundo comando mostra o que a implantação deixou pronto. Confira o projeto, o fluxo, a regra, o tópico e os três pedidos do fornecedor V101. **PO-101**, **PO-102** e **PO-103** valem R$ 4.580,00 cada. Enquanto o contador diminui, aproveite para conferir as configurações nas próximas telas.

![Os cinco campos do blueprint, o fluxo ativo, a regra habilitada e os três pedidos de compra.](images/02-orders.png)

*Os cinco campos do blueprint, o fluxo ativo, a regra habilitada e os três pedidos de compra.*

Abra **Amazon Bedrock → Data Automation → Set up projects**. Se o console oferecer **Legacy console**, use essa opção para ver o menu das capturas. Selecione o projeto com o nome do lab, clique em **Custom output** e desça até **Blueprints**. Confira a associação. É ela que informa ao projeto quais campos extrair.

![A aba de saída personalizada mostra um blueprint vinculado. O ID muda a cada execução.](images/03-custom.png)

*A aba de saída personalizada mostra um blueprint vinculado. O ID muda a cada execução.*

Abra **S3 → General purpose buckets**, filtre pelo nome completo do lab e confira a região. Mantenha o acesso privado. Os prefixos vão aparecer quando os arquivos forem gravados.

![O filtro separa o bucket deste exercício dos outros buckets da conta.](images/04-bucket.png)

*O filtro separa o bucket deste exercício dos outros buckets da conta.*

Acesse **Amazon EventBridge → Rules**, selecione o barramento **default** e abra a regra do lab. Na aba **Event pattern**, confira o nome do bucket, o evento `Object Created` e o prefixo da chave. Se você tirar esse filtro, as saídas também podem iniciar execuções. O código ainda valida o caminho antes de chamar o Bedrock.

![A regra aceita objetos criados em inbox/ no bucket do exercício.](images/05-pattern.png)

*A regra aceita objetos criados em inbox/ no bucket do exercício.*

## 3. Acompanhe três faturas na mesma máquina de estados

Em **Step Functions → State machines**, abra a máquina do exercício. Confira **Standard** e **Active**. O fluxo usa uma tarefa que espera pela resposta do analista, por isso escolhemos Standard. A lista de execuções começa vazia.

![Máquina de estados ativa antes do primeiro envio.](images/06-before.png)

*Máquina de estados ativa antes do primeiro envio.*

Clique em **Definition** e acompanhe **Extract → Wait 10s → Read output**. Se o Bedrock ainda estiver processando, o fluxo espera e consulta novamente. Uma falha de extração interrompe o processamento. Uma cobrança acima do pedido segue para a equipe financeira depois da validação.

![A definição mostra o envio da tarefa assíncrona e a consulta do resultado.](images/07-flow.png)

*A definição mostra o envio da tarefa assíncrona e a consulta do resultado.*

O [gerador de documentos](code/documents.py) cria três PDFs de uma página. Para conferir as cópias locais, execute `python3 code/documents.py` no CloudShell e use **Actions → Download file** para baixar 1.pdf, 2.pdf e 3.pdf. Imagine que o gerente da loja consultou os comprovantes e passou as informações da última coluna.

| Arquivo | Fatura | Pedido impresso | Valor | Informação da loja |
| --- | --- | --- | ---: | --- |
| match.pdf | INV-101 | PO-101 | R$ 4.580,00 | Serviço e valor conferem. |
| over.pdf | INV-102 | PO-102 | R$ 4.850,00 | O gerente não autorizou os R$ 270,00 adicionais. |
| missing.pdf | INV-103 | Em branco | R$ 4.580,00 | O comprovante de serviço confirma o PO-103. |

Espere o campo `Seconds until upload` chegar a zero. O script reserva pouco mais de cinco minutos para a [ativação dos eventos do S3](https://docs.aws.amazon.com/AmazonS3/latest/userguide/enable-event-notifications-eventbridge.html). Envie o lote uma vez.

```bash
python3 lab.py info
python3 lab.py upload batch
python3 lab.py status
```

Volte à aba **Executions**, atualize a lista e abra **Execution input and output** em cada execução. Leia a chave do arquivo para saber qual fatura você está acompanhando. A ordem pode variar. Se você tentar sobrescrever uma das amostras com a mesma chave, o S3 vai devolver um erro de pré-condição.

![Cada PDF iniciou uma execução independente.](images/08-running.png)

*Cada PDF iniciou uma execução independente.*

## 4. Confira o JSON original antes de tomar uma decisão

Abra **S3 → seu bucket → results/**. Na execução das imagens, o endereço de saída terminou com uma barra e o serviço acrescentou outra. Abra a pasta extra se ela aparecer. Você deve encontrar três identificadores nessa etapa. O quarto diretório da captura corresponde ao teste de duplicidade que faremos mais adiante.

![Cada tarefa tem um diretório próprio. Compare o identificador com o caminho exibido na execução.](images/09-jobs.png)

*Cada tarefa tem um diretório próprio. Compare o identificador com o caminho exibido na execução.*

Entre em um dos diretórios. O arquivo `job_metadata.json` contém os metadados da tarefa. Abra **0/** para acessar o primeiro documento.

![Os metadados e o diretório do primeiro documento ficam no mesmo nível.](images/10-meta.png)

*Os metadados e o diretório do primeiro documento ficam no mesmo nível.*

Você vai encontrar a saída padrão, com informações gerais do documento, e a saída personalizada. Escolha **custom_output/**.

![A saída personalizada contém os campos definidos no blueprint.](images/11-output.png)

*A saída personalizada contém os campos definidos no blueprint.*

Abra **0/** e selecione **result.json**. Baixe o arquivo em um ambiente privado. Procure `inference_result` e veja a confiança do campo `total` em `explainability_info`. A [função Lambda](code/worker.py) parte da pasta do arquivo de metadados e lê `0/custom_output/0/result.json`. Esse caminho vale para os exemplos de uma página, com um único documento e um blueprint correspondente.

![Os dois índices zero e a barra repetida fazem parte da chave que o serviço gravou.](images/12-json.png)

*Os dois índices zero e a barra repetida fazem parte da chave que o serviço gravou.*

Agora compare as três faturas pelo terminal.

```bash
python3 lab.py read
python3 lab.py status
```

![A fatura sem pedido tem um valor legível. A referência de compra continua em aberto.](images/13-confidence.png)

*A fatura sem pedido tem um valor legível. A referência de compra continua em aberto.*

Repare em um detalhe. No nosso teste, a confiança na leitura do valor de **match.pdf** ficou em torno de **0,69**. Em **missing.pdf**, chegou a **0,77**. Qual das duas seguiu automaticamente? A que tinha um pedido válido. A confiança diz respeito à leitura do campo. O código confere fornecedor, moeda e valor com o pedido. Em produção, calibre limites de confiança por campo com documentos representativos antes de automatizar lançamentos.

## 5. Entenda por que duas faturas ficaram pendentes

No **Step Functions**, abra a execução de **match.pdf**. Em **Details → Table view**, selecione **Outcome**. Compare os campos de entrada com a decisão. Acompanhe no gráfico a passagem por **Post and audit**.

![A fatura que confere com o pedido segue pelo caminho automático.](images/14-auto.png)

*A fatura que confere com o pedido segue pelo caminho automático.*

Abra **over.pdf** e selecione **Compare order**. Veja o total extraído. A [regra de comparação](code/rules.py) trabalha com centavos inteiros. A cobrança tem **485000** centavos e o pedido tem **458000**. O Bedrock acertou os dígitos. A diferença de R$ 270,00 já estava no documento enviado pelo fornecedor.

![A cobrança indica 4850.00. O valor autorizado vem do pedido de compra.](images/15-compare.png)

*A cobrança indica 4850.00. O valor autorizado vem do pedido de compra.*

Selecione **Human review**. O Lambda guarda um token em um item privado do DynamoDB, publica o motivo no SNS e encerra a chamada. A execução aguarda o analista por até uma hora. O tópico fica sem assinantes neste lab. Acompanhe a pendência pelo console.

Abra o [fluxo em Python](code/flow.py). A tarefa de revisão usa `lambda:invoke.waitForTaskToken`. Para conferir o caminho da notificação sem criar uma assinatura, abra **SNS → Topics**, procure o tópico do lab e confira **Subscriptions**. Para inspecionar a decisão, use a entrada e a saída do estado. Evite expandir o evento de agendamento, que contém o token.

![A divergência de valor interrompe o lançamento até a decisão do analista.](images/16-hold.png)

*A divergência de valor interrompe o lançamento até a decisão do analista.*

Abra **missing.pdf** no mesmo estado. Procure o pedido em branco. As três lojas contrataram o serviço pelo mesmo valor. Como você saberia qual loja fez o pedido olhando só para o total?

![A segunda pendência chega à revisão porque falta a referência da compra.](images/17-missing.png)

*A segunda pendência chega à revisão porque falta a referência da compra.*

```bash
python3 lab.py status
python3 lab.py erp
```

![Uma execução terminou e apenas a INV-101 chegou ao ERP simulado.](images/18-first.png)

*Uma execução terminou e apenas a INV-101 chegou ao ERP simulado.*

Antes de enviar as decisões, confirme **AMOUNT_MISMATCH** em over e **MISSING_PO** em missing. Se o modelo devolver outros campos, confira o PDF e o JSON primeiro. A extração pode variar. Aguarde alguns segundos para que o Lambda grave a pendência.

## 6. Recuse o valor adicional e corrija o pedido ausente

O gerente confirmou que a loja não autorizou a diferença. No CloudShell, registre a recusa. O script busca o token e chama `SendTaskSuccess`. O nome da operação pode causar confusão. O analista concluiu a tarefa com sucesso e enviou uma rejeição no conteúdo da resposta.

```bash
python3 lab.py review over reject
```

![O fluxo registra a recusa do analista e preserva o motivo original.](images/19-review.png)

*O fluxo registra a recusa do analista e preserva o motivo original.*

Para a INV-103, o comprovante de serviço do exercício confirma o **PO-103**. Informe a referência. A aplicação verifica o pedido outra vez. Se o fornecedor ou o valor estiver incorreto, a correção do número do pedido ainda deixa a fatura bloqueada.

```bash
python3 lab.py review missing correct PO-103
```

![A execução retoma pela etapa de conferência após a correção.](images/20-recheck.png)

*A execução retoma pela etapa de conferência após a correção.*

![O CloudShell recebeu a confirmação dos dois retornos sem exibir tokens.](images/21-tasks.png)

*O CloudShell recebeu a confirmação dos dois retornos sem exibir tokens.*

Aguarde alguns segundos. Volte à aba **Execution input and output** de cada execução. Em **Graph view**, observe por quais estados a fatura passou.

![A INV-101 chegou a POSTED pelo caminho automático.](images/22-post.png)

*A INV-101 chegou a POSTED pelo caminho automático.*

![A INV-103 chegou a POSTED após a correção do pedido.](images/23-fixed.png)

*A INV-103 chegou a POSTED após a correção do pedido.*

![A INV-102 terminou como REJECTED. O fluxo concluiu a tarefa de registrar a recusa.](images/24-reject.png)

*A INV-102 terminou como REJECTED. O fluxo concluiu a tarefa de registrar a recusa.*

## 7. Envie a mesma cobrança com outro nome

Imagine que o fornecedor enviou o primeiro PDF mais uma vez. Antes de continuar, confirme que a INV-101 aparece no ERP. O comando seguinte grava o mesmo conteúdo em uma nova chave.

```bash
python3 lab.py erp
python3 lab.py upload copy
```

![O arquivo copy.pdf contém a mesma INV-101, com o mesmo fornecedor, pedido e valor.](images/25-copy.png)

*O arquivo copy.pdf contém a mesma INV-101, com o mesmo fornecedor, pedido e valor.*

Repita `python3 lab.py status` até as quatro execuções terminarem. A [função Lambda](code/worker.py) monta a chave do lançamento com o fornecedor e o número da fatura. O DynamoDB só aceita a gravação se a chave ainda estiver livre. Assim, a primeira cobrança permanece intacta.

![A cópia confere com o pedido e a condição de gravação devolve DUPLICATE.](images/26-duplicate.png)

*A cópia confere com o pedido e a condição de gravação devolve DUPLICATE.*

Na aba **Executions**, conte as linhas verdes. Agora conte os lançamentos. As quatro execuções concluíram o trabalho que receberam, inclusive a que registrou a rejeição.

![Quatro execuções concluídas no Step Functions geraram dois lançamentos.](images/27-runs.png)

*Quatro execuções concluídas no Step Functions geraram dois lançamentos.*

**Dica para a prova.** A condição de gravação impede um segundo lançamento. A extração da cópia ainda consome uma página do BDA. Se a prioridade for reduzir esse custo, calcule o hash do conteúdo e reserve a chave antes de iniciar a extração. Mantenha a conferência do identificador da fatura para os casos em que o mesmo fornecedor gerar PDFs diferentes para uma única cobrança.

## 8. Confira o ERP e a trilha de auditoria

Em **DynamoDB → Tables**, abra a tabela do lab e clique em **Explore table items**. Escolha **Query**, informe a chave de partição completa em **Value** e clique em **Run**. Mantenha **All attributes** para ver o pedido e o valor. Faça uma consulta por vez. Os itens de espera guardam tokens privados e devem ficar restritos ao revisor.

- `PO#PO-102` mostra quanto o gerente autorizou.
- `ERP#V101#INV-101` localiza a primeira cobrança.
- `ERP#V101#INV-102` verifica se a cobrança rejeitada entrou no sistema.
- `ERP#V101#INV-103` permite conferir o pedido corrigido.

![O pedido PO-102 prevê 458000 centavos.](images/28-po.png)

*O pedido PO-102 prevê 458000 centavos.*

![A INV-101 ocupa uma única chave mesmo após o reenvio.](images/29-erp.png)

*A INV-101 ocupa uma única chave mesmo após o reenvio.*

![A consulta da fatura rejeitada retorna zero itens.](images/30-block.png)

*A consulta da fatura rejeitada retorna zero itens.*

![A fatura corrigida foi lançada com o pedido PO-103 e o valor de 458000 centavos.](images/31-erp103.png)

*A fatura corrigida foi lançada com o pedido PO-103 e o valor de 458000 centavos.*

```bash
python3 lab.py audit
python3 lab.py erp
```

![Quatro registros de auditoria explicam o destino dos quatro PDFs. Dois chegaram ao ERP.](images/32-ledger.png)

*Quatro registros de auditoria explicam o destino dos quatro PDFs. Dois chegaram ao ERP.*

A soma esperada é **R$ 9.160,00**. A tabela simula o contrato de um ERP. Abra [worker.py](code/worker.py) e compare os campos que vieram do documento com o valor em centavos e a referência do pedido gravados no lançamento. Em uma integração real, essa etapa adapta os dados ao formato da API financeira.

**O que cada registro prova**

O item de auditoria mantém os campos originais e finais, a regra que levou à revisão, a decisão, o resultado e o caminho do JSON. O histórico de cada execução acrescenta os horários. O exercício usa um único analista e não registra a identidade de uma pessoa verificada. Para produção, associe a identidade autenticada ao parecer e proteja a trilha contra alterações.

## 9. Resolva os erros mais comuns e remova os recursos

| Sintoma | O que conferir |
| --- | --- |
| Nenhuma execução começou | Confira a região, o bucket, o tempo de ativação, a regra e o destino. Procure os PDFs em inbox/ antes de tentar novamente. |
| A extração falhou | Confira o status do Bedrock, o projeto, as permissões do perfil e a saída no S3. Uma indisponibilidade do serviço exige investigação técnica. |
| NoSuchKey | Compare a localização do arquivo de metadados com a chave real no S3. Preserve a barra dupla e o índice do documento. No teste, corrigi esse caminho e retomei as três primeiras execuções a partir da leitura. O seu histórico pode ser mais curto. |
| A revisão continua em andamento | Confira a etapa de espera, a conta, a pasta e o limite de uma hora. Preserve o sigilo do token e do histórico completo. |
| Os resultados diferem | Confira os valores realmente extraídos, o fornecedor, a moeda e o separador decimal. O exemplo usa ponto decimal nos PDFs. |

Ao terminar, faça a limpeza mesmo se tiver interrompido o exercício. Entre na pasta original e confira o prefixo da execução antes de prosseguir. O comando esvazia e apaga o bucket exclusivo do lab. Mantenha o inventário local até o término da conferência.

```bash
python3 lab.py status
python3 lab.py audit
python3 lab.py erp
```

![No teste havia quatro execuções e nenhuma revisão pendente antes da limpeza.](images/33-preclean.png)

*No teste havia quatro execuções e nenhuma revisão pendente antes da limpeza.*

```bash
python3 lab.py delete
```

![A limpeza removeu a regra, o fluxo, a função, os dados, o projeto, o blueprint, os logs e os três papéis.](images/34-delete.png)

*A limpeza removeu a regra, o fluxo, a função, os dados, o projeto, o blueprint, os logs e os três papéis.*

Aguarde a exclusão assíncrona e consulte a conta pelo comando abaixo. Se a máquina de estados ainda estiver em exclusão, repita a verificação dentro de alguns segundos. Se uma API falhar, preserve o inventário, resolva a falha indicada e repita a limpeza desse lab.

```bash
python3 verify.py
```

![A verificação independente encontrou zero recursos do exercício nas consultas realizadas.](images/35-zero.png)

*A verificação independente encontrou zero recursos do exercício nas consultas realizadas.*

A AWS pode manter históricos, métricas, dados de cobrança e registros do CloudTrail conforme a retenção de cada serviço. Depois de conferir a pasta e eventuais alterações locais, você pode excluir o clone descartável do CloudShell. O arquivo de inventário privado fica nessa pasta.

## Dicas para o exame AIP-C01

- Se o enunciado pedir campos específicos em PDFs com layouts diferentes, pense no blueprint do BDA. Teste também o caso em que o campo está ausente.
- Se a decisão de uma pessoa levar vários minutos, acompanhe o callback do Step Functions Standard. O Lambda termina enquanto a tarefa continua aberta.
- Se o fornecedor reenviar um documento, procure o identificador da operação de negócio. Aqui, o nome do PDF mudou e o número da fatura continuou igual.

## Resumo

O fornecedor cobrou R$ 4.850,00 e o Bedrock leu esse valor corretamente. O pedido de R$ 4.580,00 deu ao financeiro o motivo para recusar a cobrança. Já a fatura sem referência pôde seguir depois que o analista conferiu o comprovante e informou o PO-103. Os quatro registros de auditoria e os dois lançamentos permitem reconstruir cada uma dessas decisões.

## Referências

- [Amazon Bedrock Data Automation · Custom output and blueprints](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-custom-output-idp.html)
- [AWS Step Functions · Wait for a callback with a task token](https://docs.aws.amazon.com/step-functions/latest/dg/connect-to-resource.html#connect-wait-token)
- [Amazon S3 · Enabling EventBridge](https://docs.aws.amazon.com/AmazonS3/latest/userguide/enable-event-notifications-eventbridge.html)
- [DynamoDB · Conditional PutItem](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_PutItem.html)
- [AWS Certified Generative AI Developer – Professional · Domain 2](https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/ai-professional-01-domain2.html)
