# Changelog

What changed in each version of Hylly, the newest first. How each part works is in the help page, the library page's
**Help**.

## 0.3.0 (2026-12-28)

- An e-book's pages turn with a swipe again on a phone whose page was left zoomed in a little, too little to see:
  each swipe moved the page a few pixels and turned nothing, while taps still turned, until the app was
  closed. A zoom that only takes away the margins counts as none now; zoomed in further, one finger still
  moves the page.
- A book's notes show, and a tap on a note's number goes to its note. Notes marked as such in an EPUB were
  hidden: a book with all its notes in a chapter of their own had that chapter blank, and a tap on a
  note's number said Loading and stopped at an empty page. After any link within a book, the bottom of the
  page has the way back, *Back to 14%, where you were*, while you read on in the part the link went to.
- Humble: a bundle whose books Humble lists under *other*, not as e-books, is downloaded like any other. Each
  of its books was asked about as an item of extras only (*Is it a title?*), so none came by itself. Where
  Humble names a title only by its file's name run together, such as *thelongdust*, the library page shows
  the book's own title, *The Long Dust*.
- Downloads take in the files you have already: `--from FOLDER`, for one shop or for `hylly download`, copies
  each file still to download that the folder has into its place instead, found by the MD5 the shop lists,
  whatever its name or folder there. So a library another program downloaded isn't downloaded again.
  StoryBundle and Manning list no MD5, so their books still come from the shop. A file itch.io or
  DriveThruRPG lists with a size other than its own was downloaded again though its MD5 matched; it's taken
  as it is now, as a download takes it. `hylly humble seed` refuses a folder that overlaps the library, and
  passes over a folder it isn't allowed to read instead of stopping there.
- Manning, a new shop: `hylly manning download` downloads the books in your Manning dashboard, those bought
  there or redeemed from a Humble bundle, and the free e-books you have asked for on manning.com, one format
  of each (the first of your `[download]` list that Manning offers: the EPUB of a programming book, else the
  PDF), each checked by the MD5 its file server gives. An early-access book's new version comes with
  `--update`. Its login is your browser's session cookie, `hylly login manning`, which Manning ends after a
  while without use: save a fresh one right before a Manning download. A download's lines say "sizes not
  listed" for files whose size the shop doesn't list (Manning lists none), instead of "0 bytes".
- Hylly takes pull requests now, read with care rather than quickly: CONTRIBUTING.md says how to send a change,
  each commit signed off under the Developer Certificate of Origin. Anything bigger than a small fix starts with an
  issue.

## 0.2.0 (2026-12-09)

- Humble: a download no longer stops when Humble's list of your library comes a few items short of its own count (issue #1). Where an item came twice on its pages, a sign that they shifted, the list is read once more; if a few items are still missing (at most about 1%), the run carries on, keeps their titles as the last saved list had them, says how many items were left out, and ends partly done. A list shorter than that still stops, and now says how many items came twice and how many had no id.
- A server whose access log is slow to write, as where a virus scanner looks at the file each time (on Windows), no longer keeps connections open while it writes: a page asking for many covers at once had some answered "busy". The log's lines are written a moment after the answers, and a server that shuts down waits a few seconds for the last of them.
- On Windows, a command or the server reading the library's marker just as another program writes it waits a
  moment for it, instead of saying the marker can't be read.
- A title's details, your lists and bookmarks fill the screen on a phone or a tablet, with *‹ Library* at the top, and open
  as a window in the middle of the page on a computer. They no longer scroll sideways: a wide cover had pushed the
  fifth star off an upright phone.
- The Inbox knows a book identical to one in your own folders, by its size and MD5, not only to a copy Hylly recorded, and
  leaves it out as already in the library.
- In the iPhone's and iPad's home-screen app, pulling the list down at its start refreshes the page, as a browser's own
  pull does: a disc at the top turns until the page is there again. *Refresh* in the Help menu shows it too, and neither
  leaves the page while the library can't be reached.
- Every e-book's text follows the size you choose under *Aa*. A book that sets its text in fixed sizes (in pixels, points,
  or words such as "small") had stayed as it was at every step. A step is now the same size in every book, as it goes by
  the book's main text, and there are two larger ones: nine in all.
- Manuals go by the folder they're in. One named by it and what it is ("Moonwake - Rule Sheet.pdf" in `manuals/Moonwake`)
  goes by that name, whole: the game had been taken for its author, and what a scan's PDF says of itself for its title.
  One whose title doesn't mention its folder ("manual") has the folder's name in front: "Moonwake - manual". A title that
  is only a program's own words ("Adobe Photoshop PDF", "Full page photo") gives way to the file's name everywhere.
- How long a copy or a backup has left goes by what each file costs and by its bytes, both learned as it runs: one that
  began with thousands of small files had its first notes say hundreds of hours.
- The PDFs of a library given by a relative path (`hylly catalog --library books`) are read: each run took them for
  files that couldn't be read just then.

## 0.1.0 (2026-11-20)

The first release. Hylly downloads the e-books, comics and RPG books you own at Humble Bundle, StoryBundle, DriveThruRPG
and itch.io, checks each file, and keeps them all in one library folder, exactly as the shops delivered them, beside
folders of books you got elsewhere. An Inbox takes in whatever you drop into one folder, each book into the folder its kind
belongs in, its subfolders read as collections and #tags. A catalog on top gives them titles, authors, series, genres and your own tags,
renaming nothing, and looks up what the files don't say in Metron, Comic Vine, Open Library and Google Books. What the rules can't settle on their own, such as two copies that may be one book, waits on the Server page, where the files can be compared side by side and one set aside. The
library server shows it all in a library page with a reader built in, and as feeds for reading apps and e-readers
(OPDS), at home or away, with users, roles and an access log. Alarms come to your phone, a backup keeps the library on
a second disk, and HyllyCopy copies hundreds of gigabytes between any two folders, a share's too, and goes on from
where it was after a stop.
