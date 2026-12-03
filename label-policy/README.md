# Label policies

The label policies a deployment holds, as files. `index.json` is the file that
`OPENDDIL_LABEL_POLICY_SET` names for the PEP and for the ingest stamp, and that
openddil-stack's `scripts/declare_label_policies.py` reads. The policy files sit
beside it.

| Member of `policy_set` | What it names |
|---|---|
| `active` | the one policy new records are stamped under |
| `no_body` | the nation-only policy of rows that carry no label body |
| `files` | every policy held; each stored row is decided under the one its body names |

`policy-nation-only.json` is the nation-only policy as a declared file. Its `id`
must be the `policy_id` that the store's `label_policy` row already holds. If it
differs, the rows stored before a change of policy are admitted for nobody.

To add a dimension, add a second file to `files` and leave `active` as it is.
Declare the new policy at every tier first. Then change `active`. Keep the
nation-only file in `files` for as long as rows name it.

A policy's content is fixed once declared, except that vocabulary values may be
added. Any other change needs a new `id`. `widen_roles` lists the roles that may
remove a holder or declare an empty set. It is `[]` for `nation`.

The id, nations and steward here are invented. The chart does not mount these
files yet.
