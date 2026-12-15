      *> PACKED: ARITH again, on packed decimal (USAGE COMP-3).
      *> Two digits a byte, the mainframe money format. Same
      *> algorithm and answers as ARITH, so the difference
      *> between the two is the cost of the representation.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. PACKED.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N          PIC 9(9)  USAGE COMP-3 VALUE 3000000.
       01 I          PIC 9(9)  USAGE COMP-3 VALUE 0.
       01 X          PIC 9(9)  USAGE COMP-3 VALUE 12345.
       01 M          PIC 9(9)  USAGE COMP-3 VALUE 1000003.
       01 ACC        PIC 9(15) USAGE COMP-3 VALUE 0.
       01 HI         PIC 9(9)  USAGE COMP-3 VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "OTEL ATTR bench.iterations " N
           DISPLAY "OTEL SPAN-BEGIN packed.loop"
           PERFORM UNTIL I >= N
               ADD 1 TO I
      *> x := (7x + 3) mod m, with the mod done by subtraction:
      *> division is where compilers disagree, and this benchmark
      *> is about addition.
               COMPUTE X = X * 7 + 3
               PERFORM UNTIL X < M
                   SUBTRACT M FROM X
               END-PERFORM
               ADD X TO ACC
               IF X > HI
                   MOVE X TO HI
               END-IF
           END-PERFORM
           DISPLAY "OTEL SPAN-END packed.loop"
           DISPLAY "ACC " ACC
           DISPLAY "HI " HI
           DISPLAY "X " X
           STOP RUN.
