      *> SORT: insertion sort of a table, by hand, the way batch
      *> programs did before the SORT verb was trusted. Quadratic on
      *> purpose: it is a benchmark of compare, MOVE and subscript.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. SORTBENCH.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N          PIC 9(9)  VALUE 4000.
       01 I          PIC 9(9)  VALUE 0.
       01 J          PIC 9(9)  VALUE 0.
       01 K          PIC 9(9)  VALUE 0.
       01 X          PIC 9(9)  VALUE 4242.
       01 M          PIC 9(9)  VALUE 999983.
       01 KEEP-VAL       PIC 9(9)  VALUE 0.
       01 BAD        PIC 9(9)  VALUE 0.
       01 CHK        PIC 9(15) VALUE 0.
       01 DONE-SW    PIC 9     VALUE 0.
       01 TBL.
          05 T       PIC 9(9) OCCURS 4000 TIMES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "OTEL ATTR bench.n " N
           DISPLAY "OTEL SPAN-BEGIN sort.fill"
           MOVE 0 TO I
           PERFORM UNTIL I >= N
               ADD 1 TO I
               COMPUTE X = X * 11 + 7
               PERFORM UNTIL X < M
                   SUBTRACT M FROM X
               END-PERFORM
               MOVE X TO T(I)
           END-PERFORM
           DISPLAY "OTEL SPAN-END sort.fill"
           DISPLAY "OTEL SPAN-BEGIN sort.insertion"
           MOVE 1 TO I
           PERFORM UNTIL I >= N
               ADD 1 TO I
               MOVE T(I) TO KEEP-VAL
               MOVE I TO J
               MOVE 0 TO DONE-SW
               PERFORM UNTIL DONE-SW = 1
                   IF J > 1
                       COMPUTE K = J - 1
                       IF T(K) > KEEP-VAL
                           MOVE T(K) TO T(J)
                           MOVE K TO J
                       ELSE
                           MOVE 1 TO DONE-SW
                       END-IF
                   ELSE
                       MOVE 1 TO DONE-SW
                   END-IF
               END-PERFORM
               MOVE KEEP-VAL TO T(J)
           END-PERFORM
           DISPLAY "OTEL SPAN-END sort.insertion"
           DISPLAY "OTEL SPAN-BEGIN sort.verify"
           MOVE 1 TO I
           PERFORM UNTIL I >= N
               ADD 1 TO I
               COMPUTE K = I - 1
               IF T(K) > T(I)
                   ADD 1 TO BAD
               END-IF
               COMPUTE CHK = CHK + T(I) * I
           END-PERFORM
           DISPLAY "OTEL SPAN-END sort.verify"
           DISPLAY "MIN " T(1)
           DISPLAY "MAX " T(N)
           DISPLAY "OUT-OF-ORDER " BAD
           DISPLAY "CHECK " CHK
           STOP RUN.
