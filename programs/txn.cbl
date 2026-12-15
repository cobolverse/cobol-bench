      *> TXN: a tiny transaction processor. Each transaction picks an
      *> account and a type, EVALUATE dispatches to a paragraph, and
      *> the paragraph posts it. Measures PERFORM of out-of-line
      *> paragraphs, EVALUATE and table updates: the shape of most
      *> COBOL ever written.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. TXN.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N          PIC 9(9)    VALUE 1000000.
       01 I          PIC 9(9)    VALUE 0.
       01 X          PIC 9(9)    VALUE 2718.
       01 M          PIC 9(9)    VALUE 65521.
       01 ACCT       PIC 9(4)    VALUE 0.
       01 KIND       PIC 9       VALUE 0.
       01 KIND-X     PIC 9(9)    VALUE 0.
       01 AMT        PIC 9(5)V99 VALUE 0.
       01 BAL        PIC S9(9)V99 VALUE 0.
       01 DEPOSITS   PIC 9(9)    VALUE 0.
       01 WITHDRAWS  PIC 9(9)    VALUE 0.
       01 DECLINES   PIC 9(9)    VALUE 0.
       01 TRANSFERS  PIC 9(9)    VALUE 0.
       01 FEES       PIC 9(9)V99 VALUE 0.
       01 TO-ACCT    PIC 9(4)    VALUE 0.
       01 TOTAL      PIC S9(13)V99 VALUE 0.
       01 ACCOUNTS.
          05 BALANCE PIC S9(9)V99 OCCURS 1000 TIMES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "OTEL ATTR bench.transactions " N
           DISPLAY "OTEL SPAN-BEGIN txn.open"
           MOVE 0 TO ACCT
           PERFORM UNTIL ACCT >= 1000
               ADD 1 TO ACCT
               COMPUTE BALANCE(ACCT) = 500.00 + ACCT
           END-PERFORM
           DISPLAY "OTEL SPAN-END txn.open"
           DISPLAY "OTEL SPAN-BEGIN txn.post"
           PERFORM UNTIL I >= N
               ADD 1 TO I
               PERFORM NEXT-RANDOM
               MOVE 0 TO ACCT
               PERFORM PICK-ACCOUNT
               EVALUATE TRUE
                   WHEN KIND < 3
                       PERFORM DEPOSIT
                   WHEN KIND < 8
                       PERFORM WITHDRAW
                   WHEN KIND = 8
                       PERFORM TRANSFER
                   WHEN OTHER
                       PERFORM MONTHLY-FEE
               END-EVALUATE
           END-PERFORM
           DISPLAY "OTEL SPAN-END txn.post"
           DISPLAY "OTEL SPAN-BEGIN txn.close"
           MOVE 0 TO ACCT
           PERFORM UNTIL ACCT >= 1000
               ADD 1 TO ACCT
               COMPUTE TOTAL = TOTAL + BALANCE(ACCT)
           END-PERFORM
           DISPLAY "OTEL SPAN-END txn.close"
           DISPLAY "DEPOSITS " DEPOSITS
           DISPLAY "WITHDRAWALS " WITHDRAWS
           DISPLAY "DECLINED " DECLINES
           DISPLAY "TRANSFERS " TRANSFERS
           DISPLAY "FEES " FEES
           DISPLAY "TOTAL " TOTAL
           STOP RUN.

       NEXT-RANDOM.
           COMPUTE X = X * 17 + 5
           PERFORM UNTIL X < M
               SUBTRACT M FROM X
           END-PERFORM.

      *> account = 1 + (x mod 1000), and kind = (next x) mod 10, by
      *> subtraction once more. Slow on purpose: it is part of the
      *> workload, and it keeps every compiler's MOD off the stand.
       PICK-ACCOUNT.
           MOVE X TO ACCT
           PERFORM UNTIL ACCT < 10000
               SUBTRACT 10000 FROM ACCT
           END-PERFORM
           PERFORM UNTIL ACCT < 1000
               SUBTRACT 1000 FROM ACCT
           END-PERFORM
           ADD 1 TO ACCT
           COMPUTE AMT = X / 100
           PERFORM NEXT-RANDOM
           MOVE X TO KIND-X
           PERFORM UNTIL KIND-X < 10000
               SUBTRACT 10000 FROM KIND-X
           END-PERFORM
           PERFORM UNTIL KIND-X < 1000
               SUBTRACT 1000 FROM KIND-X
           END-PERFORM
           PERFORM UNTIL KIND-X < 100
               SUBTRACT 100 FROM KIND-X
           END-PERFORM
           PERFORM UNTIL KIND-X < 10
               SUBTRACT 10 FROM KIND-X
           END-PERFORM
           MOVE KIND-X TO KIND.

       DEPOSIT.
           COMPUTE BALANCE(ACCT) = BALANCE(ACCT) + AMT
           ADD 1 TO DEPOSITS.

       WITHDRAW.
           IF BALANCE(ACCT) < AMT
               ADD 1 TO DECLINES
           ELSE
               COMPUTE BALANCE(ACCT) = BALANCE(ACCT) - AMT
               ADD 1 TO WITHDRAWS
           END-IF.

       TRANSFER.
           COMPUTE TO-ACCT = 1001 - ACCT
           IF BALANCE(ACCT) < AMT
               ADD 1 TO DECLINES
           ELSE
               COMPUTE BALANCE(ACCT) = BALANCE(ACCT) - AMT
               COMPUTE BALANCE(TO-ACCT) = BALANCE(TO-ACCT) + AMT
               ADD 1 TO TRANSFERS
           END-IF.

       MONTHLY-FEE.
           COMPUTE BALANCE(ACCT) = BALANCE(ACCT) - 2.50
           ADD 2.50 TO FEES.
