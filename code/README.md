# Implementation notes | Guia do código

[English lab](../README.md) · [Laboratório em português](../README.pt-BR.md)

## Run from the project root · Execute na raiz do projeto

AWS CloudShell, us-east-1, Python 3.10+, recent boto3 / boto3 atualizado. Use a separate sandbox account / Use uma conta de laboratório. Keep the local inventory private / Mantenha o inventário local em sigilo. Use only generated fixtures / Use apenas as amostras geradas.

```bash
export AWS_DEFAULT_REGION=us-east-1 AWS_REGION=us-east-1 AWS_PAGER=""
python3 -m unittest discover -s tests -v
python3 lab.py setup
python3 lab.py deploy
python3 lab.py info
```

Wait for the countdown to finish. Aguarde o contador chegar a zero.

```bash
python3 lab.py upload batch
python3 lab.py status
python3 lab.py read
```

Check each document against its order before acting. Confira cada documento e seu pedido antes de decidir. The sample store confirms PO-103 on the service receipt. A loja confirmou o PO-103 pelo comprovante do serviço.

```bash
python3 lab.py review over reject
python3 lab.py review missing correct PO-103
python3 lab.py erp
```

Wait until INV-101 has posted. Aguarde o lançamento da INV-101.

```bash
python3 lab.py upload copy
python3 lab.py status
```

Wait for all four executions to finish. Aguarde o fim das quatro execuções.

```bash
python3 lab.py audit
python3 lab.py erp
```

| File / Arquivo | Initial rule / Regra inicial | Decision / Decisão | Result / Resultado |
| --- | --- | --- | --- |
| match.pdf | MATCH | AUTO | POSTED |
| over.pdf | AMOUNT_MISMATCH | REJECT | REJECTED |
| missing.pdf | MISSING_PO | CORRECT | POSTED |
| copy.pdf | MATCH | AUTO | DUPLICATE |

## Cleanup · Limpeza

Run from the same clone. This empties its lab bucket. Use a fresh directory for a second run. Execute na mesma pasta. O comando esvazia o bucket do lab. Para repetir o exercício, use outro clone.

```bash
python3 lab.py delete
python3 verify.py
```

## Files · Arquivos

- [lab.py](../lab.py) — AWS resources, synthetic orders, event producer, review client and cleanup. Cria recursos e pedidos, envia PDFs, registra as decisões e remove os recursos.
- [documents.py](documents.py) — Single-page test PDFs with one deliberate omission. Gera as três faturas, uma delas sem o número do pedido.
- [flow.py](flow.py) — Standard ASL definition with polling and a one-hour review timeout. Define as consultas de status e a espera de até uma hora pelo analista.
- [worker.py](worker.py) — Runs BDA, reads JSON, compares orders, publishes notifications and writes the simulated ledger. Executa a extração, lê os dados, compara pedidos, publica avisos e grava os lançamentos.
- [rules.py](rules.py) — Exact monetary comparisons in minor units. Compara valores em centavos sem arredondar uma divergência.
- [verify.py](../verify.py) — Read-only check of lab names after deletion. Consulta os nomes dos recursos depois da limpeza.
- [Tests](../tests/) — Offline fixtures for the JSON path, decimals, duplicate writes, callbacks and state transitions. Testes locais para caminhos, valores, duplicatas, decisões e transições.

## Operational limits

The console user simulates a reviewer and can access the lab table. Restrict access to the table, execution history, CloudShell and inventory. A task token permits a callback with the appropriate AWS permissions. This lab never sends a token through SNS. There is no email subscription. A single lab user works on one request per key. Each task can time out after one hour. The workflow times out after 70 minutes. An expired callback requires cleanup.

The DynamoDB condition protects the posting key for an exact supplier and invoice ID. The audit and posting are separate writes. The fixture assumes one job per unique key and one full invoice per order. Real systems need normalized supplier-specific keys, persistent deduplication before inference, per-execution review keys, reviewer authentication and segregation of duties. Use transactional storage or an outbox to reconcile partial failures. Apply amount limits, evidence requirements, confidence thresholds and policy checks before connecting a payment system. The code only handles single-document PDFs in the supplied format.

## Limites do exercício

O mesmo operador faz a revisão e tem acesso à tabela. Restrinja o acesso à tabela, ao histórico, ao CloudShell e ao inventário. Quem tiver o token e as permissões necessárias pode enviar a decisão. O tópico SNS fica sem assinantes e recebe apenas o arquivo e o motivo da revisão. O lab prevê uma pendência por chave. A tarefa pode expirar em uma hora e a execução inteira em 70 minutos. Remova os recursos se o prazo expirar.

A gravação condicional protege o par fornecedor e fatura. O registro de auditoria e o lançamento são duas gravações separadas. O exercício usa uma fatura integral por pedido e um PDF simples por chave. Em produção, normalize os identificadores por fornecedor, controle reenvios antes de invocar a IA, use uma pendência por execução, autentique o analista e separe as funções. Considere transações ou o padrão outbox para recuperar falhas parciais. Defina limites de valor, evidências, confiança mínima por campo e políticas de aprovação antes de integrar um sistema de pagamentos.
