# Encryption and keeping data only as long as needed

**The goal of this step:** check that every store of client data is encrypted with the firm's own key, and decide exactly which enquiries are deleted on which day, because data that is kept is data that can leak, and the firm has promised to keep a declined enquiry for 30 days and no longer.

## Concept

Steps 5.2 to 5.4 decide where the data is and who can reach it. Two questions are left. What if someone reaches it anyway, through a copied disk or a backup sent to the wrong place? And how long is it kept? The pilot kept every enquiry for ever, including those from people the firm turned away, and nothing in it was encrypted with a key the firm controlled.

**Read alongside:** the Forward Deployed newsletter's edition 8, "Pilot to production" (Tuesday 26 January 2027), as further reading on securing.

## Theory

**Encryption at rest, and whose key.** Data written to disk encrypted is useless to someone who copies the disk without the key. AWS's Key Management Service (KMS) holds three kinds of key ([AWS KMS keys](https://docs.aws.amazon.com/kms/latest/developerguide/concepts.html)):

- a **customer managed key**, which you "create, own, and manage", with "full control" over its key policy, "enabling and disabling" it, rotation and deletion, and whose use you can audit in CloudTrail;
- an **AWS managed key**, which a service creates and uses on your behalf: you "cannot change any properties", rotate it or change its key policy;
- an **AWS owned key**, which is not even in your account: "you cannot change their policies, you cannot audit activities on these keys".

The firm's policy asks for its own key, `FIRM_KEY` (an invented ARN, Amazon Resource Name, of the form `arn:aws:kms:<region>:<account>:key/<key id>`), on every store of client data. Then the firm can see every use of it and, if it ever had to, switch it off. Disabling a key is not an instant lock, though: AWS says it "becomes unusable right away (subject to eventual consistency)", but "resources encrypted with data keys protected by the KMS key are not affected until the KMS key is used again, such as to decrypt the data key" ([enabling and disabling keys](https://docs.aws.amazon.com/kms/latest/developerguide/enabling-keys.html)). A service that already holds a decrypted data key can go on reading until it needs the KMS key again.

**Where each store names its key.** Each resource type writes it differently, from the provider's pages:

| Type | Encrypted with a KMS key when | The key |
|---|---|---|
| `aws_db_instance` | `storage_encrypted` is true | `kms_key_id` |
| `aws_s3_bucket_server_side_encryption_configuration` | `sse_algorithm` is `aws:kms` or `aws:kms:dsse` (`AES256` is S3's own key) | `kms_master_key_id` |
| `aws_dynamodb_table` | `server_side_encryption`'s `enabled` is true | its `kms_key_arn` |
| `aws_cloudwatch_log_group` | it names a key | `kms_key_id`, "The ARN of the KMS Key to use when encrypting log data" |

`key_of` reads each, and `encryption_problems` names a store with no key the plan can see and one with a key that is not the firm's. A key named by an alias (`alias/...`) is another text, so it is named too: the plan should name the key itself. The recorded plan's log group has no key: its lines are redacted (step 3.3), but they still say who did what, so the firm wants them under its key as well.

**Keeping data only as long as needed.** UK GDPR's storage limitation principle says personal data is kept no longer than it is needed ([ICO: storage limitation](https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/data-protection-principles/a-guide-to-the-data-protection-principles/storage-limitation/)). The firm's retention policy says an enquiry it did not take on (`declined`) is deleted 30 days (`RETENTION_DAYS`) after the decision. An enquiry that is still open, or that became a matter (`taken-on`), is kept under the firm's other rules. [Course 6](https://github.com/IcodeNet/icode-course-fde-data) moves the same data, and the same rules apply to its copies.

**Counted in UK days.** "30 days after the decision" means calendar days in the UK, the firm's own. London is on GMT in winter and BST, an hour ahead, in summer, so a decision at 23:30 UTC on 30 June is 00:30 on 1 July in London: its UK date is 1 July, and it is deleted on 31 July. Counted in UTC dates it would go on 30 July, a day early. `deletion_date` turns the decision into a UK date with `zoneinfo` and `Europe/London`, then adds the days; `due_for_deletion` compares it with today's UK date. Both refuse a time with no time zone, which Python would otherwise read in the computer's own zone. [Course 1's step 6.7](https://github.com/IcodeNet/icode-course-fde-python/blob/main/course/exercises/66/README.md) is where the course track first meets a time zone; a time with none is refused here as there.

**The audit log stays.** Step 4.5's log records who saw and changed each enquiry. It holds ids, not the enquiry's words, and it has its own retention, longer than the enquiries'. Deleting it with them would remove the very record that the deletion happened. `due_for_deletion` never selects an audit entry, whatever its age or fields.

## Check questions

```question
id: own-key
prompt: Why does the firm want its own customer managed key, not the service's own key?
options:
  - Because it is free
  - Because the firm controls its policy, can audit every use and can switch it off, which it cannot do with a key AWS manages or owns
  - Because AWS keys are not encrypted
answer: Because the firm controls its policy, can audit every use and can switch it off, which it cannot do with a key AWS manages or owns
explanation: >-
  All three kinds encrypt. Only a customer managed key is the firm's to control.
```

```question
id: uk-day
prompt: An enquiry is declined at 23:30 UTC on 30 June 2027. On which UK date is it deleted, with a 30-day policy?
options:
  - 30 July 2027
  - 31 July 2027
  - 1 August 2027
answer: 31 July 2027
explanation: >-
  In summer London is an hour ahead of UTC, so the decision's UK date is 1 July. Thirty days later is 31 July.
```

```question
id: audit-stays
prompt: Why is the audit log not deleted with the declined enquiries?
options:
  - Because it is too large
  - Because it has its own, longer retention and holds the record that the deletion happened
  - Because it is encrypted
answer: Because it has its own, longer retention and holds the record that the deletion happened
explanation: >-
  The log holds ids, not client words, and the firm must be able to show what happened to each enquiry.
```

```question
id: aes256
prompt: In your own words, why does the check refuse a bucket encrypted with AES256 even though its data is encrypted?
answer: >-
  AES256 here means S3 encrypts with its own key. The data is encrypted, but the firm does not control the key, cannot
  audit its use and cannot switch it off, which is what its policy asks for.
explanation: >-
  The question is not only whether data is encrypted, but with whose key.
```

## Hands-on

`main.py` gives you `FIRM_KEY`, `RETENTION_DAYS`, `UK`, `Record`, `load`, `records`, `in_plan`, `first`, `STORES` and `demo()`, and the recorded `plan.json` and `records.json`. Write four functions, and read `test_main.py` first:

- `key_of(type_, after)`: the KMS key a store is encrypted with.
- `encryption_problems(plan)`: each store not on the firm's own key.
- `deletion_date(decided_at)`: the UK date an enquiry is deleted on.
- `due_for_deletion(kept, now)`: the records to delete now.

Press **Run tests**. Then run `python main.py` in this step's folder (`.workshop/tracks/python/playgrounds/58`): the log group is named, and on 30 July 2027 one enquiry is deleted, not the one declined late on 30 June.

## Recap and next

Every store on the firm's own key, and each declined enquiry deleted on its UK day, with the audit log kept. **Next:** step 5.6, the recap of Module 5.
