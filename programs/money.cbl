      *> MONEY: fixed-point decimal, the reason COBOL still runs
      *> the world's payroll. A loan book accrues daily interest;
      *> every cent is rounded half up, and one wrong cent shows up
      *> in the final balance. Rounding is "+ 0.005, then let the
      *> V99 receiver truncate": the ROUNDED phrase is spelled two
      *> ways across the compilers under test (see README).
       IDENTIFICATION DIVISION.
       PROGRAM-ID. MONEY.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 LOANS      PIC 9(7)      VALUE 20000.
       01 DAYS       PIC 9(5)      VALUE 30.
       01 L          PIC 9(7)      VALUE 0.
       01 D          PIC 9(5)      VALUE 0.
       01 PRINCIPAL  PIC 9(9)V99   VALUE 0.
       01 BP         PIC 9(4)      VALUE 0.
       01 BAND       PIC 9(3)      VALUE 0.
       01 TIER       PIC 9(3)      VALUE 0.
       01 DAILY      PIC 9(7)V99   VALUE 0.
       01 FEE        PIC 9(5)V99   VALUE 0.
       01 BOOK       PIC 9(13)V99  VALUE 0.
       01 INTEREST   PIC 9(11)V99  VALUE 0.
       01 FEES       PIC 9(11)V99  VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "OTEL ATTR bench.loans " LOANS
           DISPLAY "OTEL ATTR bench.days " DAYS
           DISPLAY "OTEL SPAN-BEGIN money.accrue"
           PERFORM UNTIL L >= LOANS
               ADD 1 TO L
      *> principal and rate vary by loan, cycling through 997
      *> amounts and 13 rate tiers (in basis points), so nothing
      *> is constant.
               ADD 1 TO BAND
               IF BAND > 996
                   MOVE 0 TO BAND
               END-IF
               ADD 1 TO TIER
               IF TIER > 12
                   MOVE 0 TO TIER
               END-IF
               COMPUTE PRINCIPAL = 1000.00 + BAND * 137.29
               COMPUTE BP = 300 + TIER * 25
               MOVE 0 TO D
               PERFORM UNTIL D >= DAYS
                   ADD 1 TO D
                   COMPUTE DAILY = PRINCIPAL * BP / 3650000 + 0.005
                   ADD DAILY TO PRINCIPAL
                   ADD DAILY TO INTEREST
                   IF DAILY > 5.00
                       COMPUTE FEE = DAILY * 15 / 1000 + 0.005
                       SUBTRACT FEE FROM PRINCIPAL
                       ADD FEE TO FEES
                   END-IF
               END-PERFORM
               ADD PRINCIPAL TO BOOK
           END-PERFORM
           DISPLAY "OTEL SPAN-END money.accrue"
           DISPLAY "BOOK " BOOK
           DISPLAY "INTEREST " INTEREST
           DISPLAY "FEES " FEES
           STOP RUN.
