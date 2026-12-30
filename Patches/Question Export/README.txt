QUESTION EXPORT 1.2
===================
For Buzz! Quiz World PC v0.3.32-1 with Studio Patches Manager 1.3 or later. Question Studio only; the game is not changed.

Install: copy this folder into BuzzPrepare\patches\, then in Question Studio: ... > Studio patches..., and
switch it on. The checkboxes show as soon as Question Studio's window is active again.

While it is on (question list on the left):
  - Every question has a checkbox. Click the box to tick or untick it; clicking the rest of the card
    opens the question as usual.
  - Under the search box:
      Select shown          ticks every question in the list (use search and the filters first)
      Clear                 unticks everything, also questions the search is hiding
      Selected: n           all ticked questions, also the ones the search is hiding
      Delete selected...    removes all ticked questions (asks first; Ctrl+Z brings them back)
      Export selected...    saves the ticked questions as a new .buzz.json project
  - The exported project holds the ticked questions (all their languages), the custom categories they use,
    and a copy of their media in a media folder next to the file. Pick an empty folder for it. The round
    setup is not exported.
  - To add them to another pack: open that pack's project, click Import questions, choose the exported
    .buzz.json and add to the current pack.
  - Ticks are kept while you search and filter, and dropped when you open another project.

Switched off, Studio works as before.
