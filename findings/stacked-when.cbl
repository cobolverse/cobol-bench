       IDENTIFICATION DIVISION.
       PROGRAM-ID. WHENS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 K        PIC 9 VALUE 0.
       01 HITS     PIC 9 VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           MOVE 1 TO K
           EVALUATE K
               WHEN 1
               WHEN 2
                   ADD 1 TO HITS
               WHEN OTHER
                   CONTINUE
           END-EVALUATE
           DISPLAY "HITS " HITS
           STOP RUN.
