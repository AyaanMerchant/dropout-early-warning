| model | variant | deployed | validation_worst_fnr_gap | recall | precision | f1 | roc_auc | worst_fnr_gap | worst_fnr_gap_attribute | worst_selection_rate_gap | worst_selection_rate_gap_attribute |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | baseline | no | 0.400 | 0.806 | 0.634 | 0.710 | 0.856 | 0.441 | Scholarship holder | 0.541 | Scholarship holder |
| A | no_sensitive_columns | yes | 0.256 | 0.827 | 0.593 | 0.691 | 0.832 | 0.130 | Age band | 0.447 | Age band |
| A | threshold_optimizer | no | 0.462 | 0.620 | 0.765 | 0.685 | n/a | 0.456 | Debtor | 0.613 | Debtor |
| B | baseline | yes | 0.306 | 0.817 | 0.903 | 0.858 | 0.949 | 0.248 | Scholarship holder | 0.571 | Debtor |
| B | no_sensitive_columns | no | 0.306 | 0.820 | 0.869 | 0.844 | 0.946 | 0.210 | Age band | 0.475 | Age band |
| B | threshold_optimizer | no | 0.187 | 0.856 | 0.743 | 0.795 | n/a | 0.206 | Age band | 0.491 | Debtor |
