# Hands-on | Intelligent document processing with Amazon Bedrock Data Automation and AWS Step Functions

[Português (Brasil)](README.pt-BR.md)

A supplier might put the order number at the top of a PDF, tuck it into a table, or leave it out altogether. Your application still expects a field called `purchase_order`. How do you populate it across different layouts and spot the documents that need a second look?

## What is Amazon Bedrock Data Automation?

**Amazon Bedrock Data Automation (BDA)** uses generative AI to extract information from documents, images, audio, and video. For a PDF, **standard output** can give you the text and the structure of tables. That’s useful when you want to index the document. But what if your application needs just one value from a page full of numbers, such as the total due after discounts?

![A BDA blueprint guides extraction from a PDF, image, or audio recording into structured JSON.](images/bedrock-data-automation.png)

With **custom output**, you describe the fields you need in a **blueprint**. Each field has a name, a data type, and an extraction instruction. For example, our [SupplierInvoice blueprint](lab.py) defines `purchase_order` as a string and asks BDA to leave it empty if the reference is missing. That gives the application a way to flag an incomplete document for review.

A **project** brings the output settings and blueprint together. In this lab, a Lambda function starts an asynchronous job with the project ARN and the Amazon S3 locations for the input and output. Once the job finishes, the application reads the extracted fields from `inference_result` in the JSON file.

## Meet the invoice review workflow

A supermarket chain’s accounts payable team checks every invoice against a purchase order. We’ll build a workflow that compares the two documents and sends discrepancies to a person for review.

A contractor billed R$4,850 for refrigeration repairs. The store approved R$4,580. Bedrock Data Automation can read every digit correctly, yet only the purchase order reveals the extra R$270.

You’ll follow the case in Step Functions, reject the difference and supply a missing order number on another invoice. Then you’ll rename a valid invoice, submit it again and check that the simulated ERP recorded the purchase only once.

**Time** 35–55 minutes including cleanup · **Region** US East (N. Virginia), `us-east-1` · **Level** Intermediate

**Estimated cost** Allow US$0.20–1 for a short run at US East rates, with four synthetic one-page documents and prompt cleanup. At the [custom document rate](https://aws.amazon.com/bedrock/pricing/) of $0.040 per page for up to 30 fields, four pages cost $0.16 for that component. Add storage, requests, logs, workflow transitions and compute. Pricing checked in December 2026. Retries, extra files, existing usage and taxes can change your bill. The scripts have no spending cap.

[Deployment and cleanup](lab.py) · [Extraction and posting](code/worker.py) · [State machine](code/flow.py) · [Business rules](code/rules.py) · [Runbook](code/README.md)

## Event-driven invoice processing with S3, EventBridge and Step Functions Standard

![An invoice travels from S3 through EventBridge and Step Functions to Bedrock Data Automation. The review callback resumes validation before a conditional DynamoDB write.](images/architecture-en.png)

*Ten steps from the supplier’s PDF to an accounting entry. Both S3 icons refer to the same private bucket. [Editable AWS diagram](architecture/invoice-en.svg).*

1. **Upload.** You act as the supplier in CloudShell. The script writes one PDF per request under `inbox/`.
2. **Filter.** Amazon S3 delivers object creation events to EventBridge. The rule selects only the lab bucket and that prefix.
3. **Start.** The target role can start this Standard state machine. Its input contains the object key. The runner role invokes one Lambda function.
4. **Dispatch.** Step Functions calls the worker, waits ten seconds and checks job status. There’s no Lambda running during the wait.
5. **Extract.** Lambda calls `InvokeDataAutomationAsync` and uses the returned `invocationArn` to check progress with `GetDataAutomationStatus` on subsequent invocations.
6. **Store.** BDA writes metadata, standard output and custom output under `results/`. This prefix stays outside the rule.
7. **Read.** Lambda follows the location returned by the job, loads the single document’s JSON and keeps confidence scores alongside the field values.
8. **Reconcile.** Lambda reads the order from DynamoDB. The state machine chooses automatic posting or review. The same table simulates an ERP and records an audit trail.
9. **Pause.** For an exception, Lambda stores a private task token and publishes the reason to Amazon SNS. The topic has zero subscriptions. Use the execution history as your work queue.
10. **Resume.** You act as the analyst from CloudShell. The client sends your decision to Step Functions. The worker checks the order again before making a conditional write.

<details>
<summary>Text version of the architecture</summary>

```mermaid
flowchart LR
  U[CloudShell] --> S[S3 inbox] --> E[EventBridge] --> F[Step Functions Standard]
  F --> L[Lambda] --> B[Bedrock Data Automation]
  B --> R[S3 results] --> L
  L --> D[(DynamoDB)]
  F -->|Exception| H[Human review via Lambda]
  H --> N[Amazon SNS]
  H -->|Save token| D
  U -->|Retrieve token| D
  U -->|SendTaskSuccess| F
```

</details>

## Prerequisites

- [ ] Sign in to a disposable AWS account in **US East (N. Virginia)**. Use an authorized lab role. Check the account before running any creation command.
- [ ] You need CloudShell, IAM role creation, inline policies, PassRole for the lab roles, access to create and delete the services shown above and CloudWatch log groups. The reviewer needs DynamoDB access and `states:SendTaskSuccess`. The verification command also lists resources and checks the three IAM roles.
- [ ] Confirm access to BDA document blueprints, projects and the US data automation profile. Check the account’s concurrent job quota. The exercise submits three jobs close together. Use only the fictional files supplied here.
- [ ] Allow a CloudShell home directory, Git, Python 3.10+ and a recent boto3. Set a budget alert. The account must permit the temporary resources and regional processing. Keep access to task tokens limited to the reviewer.

**Permissions and data.** You play both roles in the same session. Read the [operational limits](code/README.md#operational-limits) for token handling, separation of duties and the audit model. Use a dedicated account. The US profile can process input in other US Regions.

## 1. Prepare AWS CloudShell

#### Explore the project

📂 **bedrock-invoice-review-lab/**<br>
├─ 📄 [`code/documents.py`](code/documents.py) — generates sample invoices<br>
├─ 📄 [`code/rules.py`](code/rules.py) — checks amounts<br>
└─ 📄 [`code/flow.py`](code/flow.py) — defines review steps

☁️ **What will we create on AWS?**

Deployment starts with `lab.py setup`. S3 stores invoices. The lab configures Bedrock Data Automation for extraction, Step Functions and Lambda for validation, and DynamoDB for records.

Open the console, select **N. Virginia** in the region selector and choose **CloudShell** in the top bar. Use a standard shell with persistent home storage. In **Preferences**, increase the terminal font if needed. CloudShell uses your console session.

If this is your first time in the console, choose **Sign in to the Console** and select the sandbox account and lab role. Close the CloudShell welcome dialog and wait for the prompt. The screenshots use the **Large** terminal font. Both editions use the same English sample PDFs and console labels.

```bash
export AWS_REGION=us-east-1 AWS_DEFAULT_REGION=us-east-1 AWS_PAGER=""
aws --version
python3 --version
echo "$AWS_REGION"
```

![Check the region and installed tools before creating anything.](images/01-region.png)

*Check the region and installed tools before creating anything.*

Clone into a new directory. Keep this tab open and run every lab command from the repository root. If you reconnect, return to the same directory. The protected local file `.invoice.json` holds the resource inventory used for cleanup.

```bash
LAB_DIR="invoice-$(date +%s)"
git clone https://github.com/higorbarbosa/bedrock-invoice-review-lab.git "$LAB_DIR"
cd "$LAB_DIR"
ls -1
```

Check that the listing includes `code`. If it’s missing, check your directory with `pwd` before continuing.

```bash
python3 -m unittest discover -s tests -v
python3 -c "import boto3; print(boto3.__version__)"
```

If the SDK is missing or a Data Automation operation is unknown, run `python3 -m pip install --user --upgrade boto3` in the standard CloudShell environment. See the [CloudShell guide](https://docs.aws.amazon.com/cloudshell/latest/userguide/welcome.html) for environment details.

## 2. Define the fields and seed the purchase orders

Use synthetic data only. The script chooses a new bucket name for this run. If provisioning stops halfway, go to Step 9. The script records the resources as each service responds.

```bash
python3 lab.py setup
```

Copy the generated `bill-` name. Use it as your console filter throughout the lab. Setup blocks public S3 access, creates the document blueprint and associates it with a live project. Open [lab.py](lab.py) and read the field instructions. The supplier code identifies the vendor. The invoice ID identifies the bill. The purchase order links it to an independent record. If the order is absent, the instruction asks the extractor to leave it blank. Guessing an order number from the invoice ID would hide the very exception we want to catch.

```bash
python3 lab.py deploy
python3 lab.py info
```

Deploy creates the workflow, worker, table, notification topic, log group, rule and IAM roles. It seeds **PO-101**, **PO-102** and **PO-103** for V101. Each is worth R$4,580. Check that the project is complete, the workflow is active and the rule is enabled. While the upload timer counts down, visit the next four screens.

![Five blueprint fields, three orders and a countdown to the first upload.](images/02-orders.png)

*Five blueprint fields, three orders and a countdown to the first upload.*

In **Amazon Bedrock → Data Automation → Set up projects**, open the project with your prefix. If your dashboard offers **Legacy console**, use it to reach the navigation shown here. Select **Custom output** and scroll to **Blueprints**. Check for one custom blueprint. The list of saved projects and the list of associated blueprints answer different questions. The association tells the job which fields to return.

![The project has one custom blueprint associated with it. Your ID will differ.](images/03-custom.png)

*The project has one custom blueprint associated with it. Your ID will differ.*

Open **S3 → General purpose buckets**. Filter by the complete lab name and verify the Region. Keep the bucket private. Its prefixes appear as objects arrive.

![The filtered bucket list identifies the private workspace for this run.](images/04-bucket.png)

*The filtered bucket list identifies the private workspace for this run.*

In **Amazon EventBridge → Rules**, select the **default** bus and open the lab rule. Under **Event pattern**, find the bucket name, `Object Created` and the key prefix. If you remove the prefix filter, output files can start unrelated executions. The worker also checks the input path before submitting a job.

![Only objects created under inbox/ in this bucket should start a workflow.](images/05-pattern.png)

*Only objects created under inbox/ in this bucket should start a workflow.*

## 3. Follow three invoices through the same workflow

In **Step Functions → State machines**, open your lab. Check **Standard** and **Active**. The callback in this exercise needs a Standard workflow. A new machine starts with an empty execution list.

![The active state machine before any PDFs arrive.](images/06-before.png)

*The active state machine before any PDFs arrive.*

Choose **Definition**. Follow **Extract → Wait 10s → Read output**. If the job is still running, the workflow waits again. A terminal extraction failure follows its own failure path. An amount mismatch becomes a business decision later in the flow.

![The first three states submit and check the same extraction job.](images/07-flow.png)

*The first three states submit and check the same extraction job.*

The [sample generator](code/documents.py) creates these one-page invoices in memory. In CloudShell, run `python3 code/documents.py` if you want local copies to download through **Actions → Download file**. Compare 1.pdf, 2.pdf and 3.pdf. You are the reviewer and have the following independent information from the store.

| PDF | Invoice | Printed order | Total | Evidence available to you |
| --- | --- | --- | ---: | --- |
| match.pdf | INV-101 | PO-101 | R$4,580 | The service and charge match. |
| over.pdf | INV-102 | PO-102 | R$4,850 | The store did not authorize an additional R$270. |
| missing.pdf | INV-103 | Blank | R$4,580 | The service receipt confirms PO-103. |

Wait for `Seconds until upload` to reach zero. Allow just over five minutes for S3 to deliver events to EventBridge. The [S3 documentation](https://docs.aws.amazon.com/AmazonS3/latest/userguide/enable-event-notifications-eventbridge.html) explains the activation delay. Run the batch once.

```bash
python3 lab.py info
python3 lab.py upload batch
python3 lab.py status
```

Return to **Executions**, refresh and look for three runs. Open **Execution input and output** to identify the key for each. Sort order and execution IDs vary. A second upload with the same key receives a precondition error to protect the original file.

![Three uploads started three independent executions.](images/08-running.png)

*Three uploads started three independent executions.*

## 4. Find the original JSON before evaluating the invoice

Open **S3 → your bucket → results/**. In this run the output URI ended in a slash and the service appended another one. Open the extra slash if it appears. You should initially see three job IDs. The screenshot includes the fourth job from the duplicate test later in the lab.

![Each job has its own directory. Match the ID with the source shown by the workflow.](images/09-jobs.png)

*Each job has its own directory. Match the ID with the source shown by the workflow.*

Open a job. The file `job_metadata.json` describes the job. The folder `0/` holds the first asset.

![The job manifest and the first processed asset sit side by side.](images/10-meta.png)

*The job manifest and the first processed asset sit side by side.*

Open **0/**. Standard output carries general document information. Select **custom_output/** to inspect the fields you requested.

![Standard output and blueprint output have separate paths.](images/11-output.png)

*Standard output and blueprint output have separate paths.*

Continue into **0/** and select **result.json**. Open or download the file privately. Look for `inference_result` and the confidence of the total in `explainability_info`. The [worker](code/worker.py) uses the parent of the returned metadata URI and reads `0/custom_output/0/result.json`. That path assumes one asset and one matched blueprint per file.

![The structured output for one invoice. Preserve both zero indexes and any repeated slash.](images/12-json.png)

*The structured output for one invoice. Preserve both zero indexes and any repeated slash.*

Now compare all three documents without opening three JSON files.

```bash
python3 lab.py read
python3 lab.py status
```

![The invoice with the blank order has a readable total. The rule still needs a purchase order.](images/13-confidence.png)

*The invoice with the blank order has a readable total. The rule still needs a purchase order.*

In this run, the total on **match.pdf** had a confidence of about **0.69**. The total on **missing.pdf** scored about **0.77**. Which one posted automatically? The one with the matching order. The score describes extraction. The code compares the vendor, currency and exact amount against a separate record. A production team should calibrate confidence thresholds for each critical field on representative documents before allowing automatic posting.

## 5. Inspect the choice and review two exceptions

Return to **Step Functions**. Select the execution for **match.pdf**, open **Details → Table view** and select **Outcome**. In **Step details** compare the source fields with the decision. In the graph, follow the branch through **Post and audit**.

![The valid invoice reaches the automatic posting branch.](images/14-auto.png)

*The valid invoice reaches the automatic posting branch.*

Open **over.pdf** and select **Compare order**. Review the extracted total and the purchase order. The [comparison function](code/rules.py) converts amounts into integer cents. The invoice contains **485000** cents. The order authorizes **458000**. The model can read every digit correctly and the supplier can still be charging R$270 too much.

![The model extracted 4850.00 from the invoice. The purchase order is the independent reference.](images/15-compare.png)

*The model extracted 4850.00 from the invoice. The purchase order is the independent reference.*

Select **Human review**. The worker saves a task token in a private DynamoDB item and publishes the reason to SNS. The function returns. The workflow remains running while it waits up to one hour for the reviewer. The lab leaves the topic unsubscribed, so check the console instead of waiting for an email.

Open the [workflow definition](code/flow.py). The review task uses `lambda:invoke.waitForTaskToken`. To check the notification path without subscribing, open **SNS → Topics**, select the lab topic and check **Subscriptions**. Use the state input and output for your investigation. Keep the scheduled task payload private because it carries the token.

![The overcharge pauses at Human review before any posting.](images/16-hold.png)

*The overcharge pauses at Human review before any posting.*

Now open **missing.pdf** at the same state. Look for an empty purchase order. The matching total alone cannot tell you which store ordered the work.

![An empty purchase order takes the second invoice to the same review step.](images/17-missing.png)

*An empty purchase order takes the second invoice to the same review step.*

```bash
python3 lab.py status
python3 lab.py erp
```

![One execution has finished. Only INV-101 is in the simulated ERP.](images/18-first.png)

*One execution has finished. Only INV-101 is in the simulated ERP.*

Before continuing, confirm **AMOUNT_MISMATCH** for over and **MISSING_PO** for missing. If your extraction differs, inspect the PDF and the job output before sending a callback. The model can vary. Give the callback a few seconds to store the pending item.

## 6. Reject the extra charge and correct the missing order

The store manager confirmed the extra charge was never authorized. In CloudShell, submit the rejection. The helper retrieves the token and sends a decision using `SendTaskSuccess`. In this API, success means the reviewer completed the task. The decision in the payload determines the invoice outcome.

```bash
python3 lab.py review over reject
```

![The analyst’s decision goes through the workflow for recording.](images/19-review.png)

*The analyst’s decision goes through the workflow for recording.*

For INV-103, the signed service receipt in our scenario gives you **PO-103**. Use that reference and ask the application to repeat the same checks. A different amount or vendor will still block posting.

```bash
python3 lab.py review missing correct PO-103
```

![The correction branch rechecks the vendor, order, currency and amount.](images/20-recheck.png)

*The correction branch rechecks the vendor, order, currency and amount.*

![Both callbacks were accepted. The operator never needs to paste a task token.](images/21-tasks.png)

*Both callbacks were accepted. The operator never needs to paste a task token.*

Wait a few seconds. Check **Execution input and output** for each file. Use **Graph view** to compare the paths. An automatic match skips the callback.

![INV-101 reaches POSTED automatically.](images/22-post.png)

*INV-101 reaches POSTED automatically.*

![INV-103 reaches POSTED after the reviewer supplies PO-103.](images/23-fixed.png)

*INV-103 reaches POSTED after the reviewer supplies PO-103.*

![INV-102 returns REJECTED even though the workflow completed successfully.](images/24-reject.png)

*INV-102 returns REJECTED even though the workflow completed successfully.*

## 7. Try to post the same supplier invoice twice

Suppose the supplier resends the original attachment as **copy.pdf**. Put it under a new object key after the first posting is visible.

```bash
python3 lab.py erp
python3 lab.py upload copy
```

![A new key carries the same vendor, invoice number, order and amount.](images/25-copy.png)

*A new key carries the same vendor, invoice number, order and amount.*

Repeat `python3 lab.py status` until all four runs finish. The [Lambda function](code/worker.py) builds a key from vendor and invoice number. DynamoDB accepts the write only if the key is absent. The second attempt leaves the original intact.

![The fourth extraction matches the order, but the conditional write returns DUPLICATE.](images/26-duplicate.png)

*The fourth extraction matches the order, but the conditional write returns DUPLICATE.*

Open the machine’s **Executions** tab. Count the green rows, then count the postings. The numbers answer two different questions.

![Four successful executions include a rejection and a duplicate.](images/27-runs.png)

*Four successful executions include a rejection and a duplicate.*

**Exam tip.** The condition prevents a second posting. BDA still processed another page. If avoiding repeated inference is the priority, hash the content and reserve that hash before starting extraction. Keep the invoice key as well. A supplier can export two different PDFs for the same bill.

## 8. Reconcile the ledger and inspect the audit trail

In **DynamoDB → Tables**, select the lab table and **Explore table items**. Choose **Query**. Enter the entire partition key in **Value**, then choose **Run**. Keep **All attributes**. Query one key at a time and avoid opening waiting records, which contain private tokens.

- `PO#PO-102` retrieves the order used to challenge the bill.
- `ERP#V101#INV-101` retrieves the first posting.
- `ERP#V101#INV-102` checks for a rejected invoice.
- `ERP#V101#INV-103` verifies the corrected reference.

![PO-102 authorizes 458000 cents.](images/28-po.png)

*PO-102 authorizes 458000 cents.*

![The original invoice occupies a single key, even after the retry under a new name.](images/29-erp.png)

*The original invoice occupies a single key, even after the retry under a new name.*

![The rejected invoice returns zero items.](images/30-block.png)

*The rejected invoice returns zero items.*

![The corrected entry includes PO-103 and 458000 cents.](images/31-erp103.png)

*The corrected entry includes PO-103 and 458000 cents.*

```bash
python3 lab.py audit
python3 lab.py erp
```

![Four audit records and two postings. Together they account for every PDF.](images/32-ledger.png)

*Four audit records and two postings. Together they account for every PDF.*

The expected ledger totals **R$9,160**. This table simulates the ERP’s API contract. In [worker.py](code/worker.py), compare the extracted field names with the integer amount and order reference in the posting. This is where a real integration would translate a request for the accounting API.

**What each record proves**

The audit row retains the original and final fields, the first rule, the decision, the outcome and the source JSON path. Execution history adds timestamps. The exercise assumes one reviewer and does not establish an authenticated person’s identity. A production review system should bind each decision to the authenticated reviewer and protect its history against edits.

## 9. Troubleshoot and remove the lab

| Symptom | What to do |
| --- | --- |
| No executions | Confirm the Region, bucket, delivery delay, rule and target. Check inbox/ before retrying. |
| Extraction failed | Inspect the Bedrock status, project, profile permissions and S3 output. A timeout or service error needs a technical investigation. |
| NoSuchKey | Compare the metadata location with the real S3 key. Preserve the double slash and first asset index. In the test run I fixed this path and redrove the first three executions from the failed read. A fresh run can have a shorter history. |
| Review still running | Wait for the hold task, use the same account and lab directory, and check the one-hour timeout. Never share the token or the full execution history. |
| Unexpected rules | Check vendor, order, currency and decimal format. The sample parser expects a decimal point. Record what the model actually returned. |

When finished, run the following commands even if you stopped partway through. Use the same working directory. Check that the displayed name belongs to your lab. Delete removes the entire dedicated bucket and its contents. Keep the private inventory until verification finishes.

```bash
python3 lab.py status
python3 lab.py audit
python3 lab.py erp
```

![In the test run there were four executions and no pending reviews before deletion.](images/33-preclean.png)

*In the test run there were four executions and no pending reviews before deletion.*

```bash
python3 lab.py delete
```

![The cleanup removes the rule, workflow, worker, storage, extraction configuration, log group and three roles.](images/34-delete.png)

*The cleanup removes the rule, workflow, worker, storage, extraction configuration, log group and three roles.*

Wait for removal to propagate, then check the account. Retry the check if a state machine is still deleting. If a call fails, keep the inventory, inspect the specific service and repeat deletion for that lab. The script deliberately uses the saved names.

```bash
python3 verify.py
```

![Independent checks returned zero remaining named resources.](images/35-zero.png)

*Independent checks returned zero remaining named resources.*

AWS can retain execution history, metrics, billing and CloudTrail records according to service policies. Delete only your disposable clone after checking the directory and any local edits. The private inventory will otherwise remain in CloudShell.

## What to remember for AIP-C01

- When the application needs the same named fields from varying PDF layouts, define the schema in a BDA blueprint. Test how it behaves when a field is absent.
- When a reviewer might take several minutes, trace the callback in Step Functions Standard. Lambda can finish while the task stays open.
- When a second document arrives, ask which identifier represents the business operation. Here the object key changes and the invoice number stays the same.

## Summary

The supplier charged R$4,850. The extractor read that amount correctly. The order for R$4,580 gave the reviewer a reason to reject it. The missing reference took a different path because a person could verify it and run the comparison again. You can prove both decisions by looking at the two ERP keys and four audit entries.

## References

- [Amazon Bedrock Data Automation · Custom output and blueprints](https://docs.aws.amazon.com/bedrock/latest/userguide/bda-custom-output-idp.html)
- [AWS Step Functions · Wait for a callback with a task token](https://docs.aws.amazon.com/step-functions/latest/dg/connect-to-resource.html#connect-wait-token)
- [Amazon S3 · Enabling EventBridge](https://docs.aws.amazon.com/AmazonS3/latest/userguide/enable-event-notifications-eventbridge.html)
- [DynamoDB · Conditional PutItem](https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_PutItem.html)
- [AWS Certified Generative AI Developer – Professional · Domain 2](https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01/ai-professional-01-domain2.html)
