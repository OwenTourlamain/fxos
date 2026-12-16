# This board's identity. Local: written once when the board is set up; OTA never changes it.

# This board's number, 1-63. boards.json in the repo maps it to a diorama (boards/<name>/),
# and the six outputs show it in binary for 1.5 s at every boot (board 10 = 001010).
BOARD_ID = 1

# Which branch's build to follow. Point one board at a test branch to try changes there first.
OTA_CHANNEL = "main"
