      *> STRINGS: build a CSV record with STRING, split it again
      *> with UNSTRING, and count and rewrite characters with
      *> INSPECT. Every batch job that reads a feed does this.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. STRINGS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N          PIC 9(9)  VALUE 300000.
       01 I          PIC 9(9)  VALUE 0.
       01 X          PIC 9(6)  VALUE 31337.
       01 M          PIC 9(6)  VALUE 99991.
       01 CODE-NUM   PIC 9(6)  VALUE 0.
       01 QTY        PIC 9(4)  VALUE 0.
       01 REC        PIC X(60) VALUE SPACES.
       01 F1         PIC X(12) VALUE SPACES.
       01 F2         PIC X(12) VALUE SPACES.
       01 F3         PIC X(12) VALUE SPACES.
       01 F4         PIC X(12) VALUE SPACES.
       01 FIELDS     PIC 9(4)  VALUE 0.
       01 COMMAS     PIC 9(4)  VALUE 0.
       01 ZEROS-N    PIC 9(4)  VALUE 0.
       01 T-COMMAS   PIC 9(12) VALUE 0.
       01 T-ZEROS    PIC 9(12) VALUE 0.
       01 T-FIELDS   PIC 9(12) VALUE 0.
       01 T-QTY      PIC 9(12) VALUE 0.
       01 REGION     PIC X(5)  VALUE SPACES.
       01 R          PIC 9     VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           DISPLAY "OTEL ATTR bench.records " N
           DISPLAY "OTEL SPAN-BEGIN strings.loop"
           PERFORM UNTIL I >= N
               ADD 1 TO I
               COMPUTE X = X * 5 + 3
               PERFORM UNTIL X < M
                   SUBTRACT M FROM X
               END-PERFORM
               MOVE X TO CODE-NUM
               ADD 7 TO QTY
               IF QTY > 9000
                   MOVE 1 TO QTY
               END-IF
               ADD 1 TO R
               IF R > 4
                   MOVE 1 TO R
               END-IF
               EVALUATE R
                   WHEN 1 MOVE "NORTH" TO REGION
                   WHEN 2 MOVE "SOUTH" TO REGION
                   WHEN 3 MOVE "EAST" TO REGION
                   WHEN OTHER MOVE "WEST" TO REGION
               END-EVALUATE
               MOVE SPACES TO REC
               STRING "ACCT" DELIMITED BY SIZE
                      CODE-NUM DELIMITED BY SIZE
                      "," DELIMITED BY SIZE
                      REGION DELIMITED BY SPACE
                      "," DELIMITED BY SIZE
                      QTY DELIMITED BY SIZE
                      ",END" DELIMITED BY SIZE
                      INTO REC
               MOVE SPACES TO F1
               MOVE SPACES TO F2
               MOVE SPACES TO F3
               MOVE SPACES TO F4
               MOVE 0 TO FIELDS
               UNSTRING REC DELIMITED BY ","
                   INTO F1 F2 F3 F4
               IF NOT F1 = SPACES
                   ADD 1 TO FIELDS
               END-IF
               IF NOT F2 = SPACES
                   ADD 1 TO FIELDS
               END-IF
               IF NOT F3 = SPACES
                   ADD 1 TO FIELDS
               END-IF
               IF NOT F4 = SPACES
                   ADD 1 TO FIELDS
               END-IF
               MOVE 0 TO COMMAS
               MOVE 0 TO ZEROS-N
               INSPECT REC TALLYING COMMAS FOR ALL ","
               INSPECT REC TALLYING ZEROS-N FOR ALL "0"
               INSPECT REC REPLACING ALL "," BY ";"
               ADD COMMAS TO T-COMMAS
               ADD ZEROS-N TO T-ZEROS
               ADD FIELDS TO T-FIELDS
               IF F2 = "NORTH"
                   ADD 1 TO T-QTY
               END-IF
           END-PERFORM
           DISPLAY "OTEL SPAN-END strings.loop"
           DISPLAY "LAST " REC
           DISPLAY "FIELDS " T-FIELDS
           DISPLAY "COMMAS " T-COMMAS
           DISPLAY "ZEROS " T-ZEROS
           DISPLAY "NORTH " T-QTY
           STOP RUN.
