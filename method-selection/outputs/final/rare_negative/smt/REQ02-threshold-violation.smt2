; benchmark generated from python API
(set-info :status unknown)
(declare-fun clearing_cents () Int)
(declare-fun ledger_cents () Int)
(assert
 (and (and (>= ledger_cents (- 99999999999999)) (<= ledger_cents 99999999999999)) (and (>= clearing_cents (- 99999999999999)) (<= clearing_cents 99999999999999))))
(assert
 (let (($x76 (or (< (- ledger_cents clearing_cents) (- 10)) (> (- ledger_cents clearing_cents) 10))))
(let (($x1128 (and (and true (= 27182818284590 ledger_cents)) (not (= 27182818284601 clearing_cents)))))
(let ((?x2759 (- ledger_cents clearing_cents)))
(let (($x50 (< ?x2759 0)))
(let ((?x55 (ite $x50 (- ?x2759) ?x2759)))
(let (($x1874 (and true (< 10 ?x55))))
(let (($x1867 (or (and $x1874 (and true (not (= 27182818284590 ledger_cents)))) (and $x1874 $x1128))))
(xor $x1867 $x76)))))))))
(check-sat)
