      *> SIEVE: the Sieve of Eratosthenes over a one-byte-per-number
      *> table. Measures subscripting (OCCURS) and tight loops; a
      *> runtime that bounds-checks every subscript pays here.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. SIEVE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 LIMIT-N    PIC 9(9)  VALUE 2000000.
       01 I          PIC 9(9)  VALUE 0.
       01 J          PIC 9(9)  VALUE 0.
       01 SQ         PIC 9(18) VALUE 0.
       01 PRIMES     PIC 9(9)  VALUE 0.
       01 LAST-P     PIC 9(9)  VALUE 0.
       01 PSUM       PIC 9(15) VALUE 0.
       01 FLAGS.
          05 FLAG    PIC 9 OCCURS 2000000 TIMES.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "OTEL ATTR bench.limit " LIMIT-N
           DISPLAY "OTEL SPAN-BEGIN sieve.init"
           MOVE 0 TO I
           PERFORM UNTIL I >= LIMIT-N
               ADD 1 TO I
               MOVE 1 TO FLAG(I)
           END-PERFORM
           MOVE 0 TO FLAG(1)
           DISPLAY "OTEL SPAN-END sieve.init"
           DISPLAY "OTEL SPAN-BEGIN sieve.mark"
           MOVE 2 TO I
           COMPUTE SQ = I * I
           PERFORM UNTIL SQ > LIMIT-N
               IF FLAG(I) = 1
                   MOVE SQ TO J
                   PERFORM UNTIL J > LIMIT-N
                       MOVE 0 TO FLAG(J)
                       ADD I TO J
                   END-PERFORM
               END-IF
               ADD 1 TO I
               COMPUTE SQ = I * I
           END-PERFORM
           DISPLAY "OTEL SPAN-END sieve.mark"
           DISPLAY "OTEL SPAN-BEGIN sieve.count"
           MOVE 0 TO I
           PERFORM UNTIL I >= LIMIT-N
               ADD 1 TO I
               IF FLAG(I) = 1
                   ADD 1 TO PRIMES
                   ADD I TO PSUM
                   MOVE I TO LAST-P
               END-IF
           END-PERFORM
           DISPLAY "OTEL SPAN-END sieve.count"
           DISPLAY "PRIMES " PRIMES
           DISPLAY "LARGEST " LAST-P
           DISPLAY "SUM " PSUM
           STOP RUN.
