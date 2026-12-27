# Changelog

Beta 0.3.107 - 2026-12-27
 - New : The settings page now explains how to log in using your browser or the Libby app, and the button has been renamed to "Log in with calibre's internal browser"
 - New : The internal browser now opens on the screen with the "Display Setup Code" option
 - New : The setup code box is now in an "Alternative method" section, which is hidden while you use the internal browser, with a "How do I get this?" link
 - New : The Help link on the settings page now opens the setup guide
 
 - Fix : Fixed the plugin showing as configured, but not showing anything, when logging in to an account with no library cards
 - Fix : A failed login no longer replaces your existing login
 - Fix : The setup code box no longer shows 00000000 after logging in

Beta 0.3.106 - 2026-12-22
 - New : Added a "Log in with browser..." button to the settings, which opens libbyapp.com in a browser window so you can log in without needing a setup code. The setup code is still available as a fallback.
 - New : The defaults for new setups have changed. "Include titles without downloadable formats" is now on and "Hide unavailable holds" is now off. Existing settings are not changed.

 - Fix : Fixed the Return key not starting a search after switching between basic and advanced search (see https://github.com/sgmoore/libby-calibre-plugin/issues/11)
 - Fix : Fixed crash opening the plugin when Libby Tags is disabled

Beta 0.3.105 - 2026-12-15
 - New : Added a Libby Tags tab to view and borrow tagged books, and the Borrowed tag is kept up to date
 - New : Added an option to the search screen to tag a book, including adding this to your wishlist.
 - New : The search screen results will also show if a book is already tagged including books tagged as borrowed
 - New : The search screen results also show if a book is currently on loan or on hold.
 - New : Added a Return button to the Loans tab
 - New : The "Allow Columns to be resized" option (right-click a column header) is now available in all tabs, not just Advanced Search
 - New : Download watcher: after opening a book in the browser the plugin watches the downloads folder for the file and imports it (thanks to spudone, see https://github.com/sgmoore/libby-calibre-plugin/pull/18)
 - New : Options to automatically create an entry in calibre after borrowing and import the book, to automatically download books via the website, and to automatically open audiobooks in your browser after borrowing
 - New : Downloads folder setting (defaults to ~/Downloads)
 
 - Fix : Fixed crash borrowing a tagged book with no card id
 - Fix : Logging for jobs is now shown if you select 'Show job details'
 
Version 0.3.0 - 2026-02-09 
 - Fix : Fixed another issue sorting by wait days
 - Fix : Fix for issue with custom column names (see https://github.com/sgmoore/libby-calibre-plugin/issues/12)
 - Fix : Possible fix for issue with lucky day loan
 - Fix : No longer displays option to 'Borrow and download' loan (as that feature does not work)

Version 0.2.104 - 2025-12-05 Beta 
- New Logging has been inproved and extended.
    More personal/sensitive information has been removed or redacted from the log files including email address.
    Json data has been reformatted to make it more readable

Version 0.2.103 - 2025-07-19 Beta 
 - Fix: Fixed issue with sorting search results by series if there were more than 99 books in the series.
 - New: Added option to manually resize the columns widths in advanced search results table.
 
Version 0.2.102 - 2025-06-19 Beta 
 - Fix: Fixed error clicking the "Clear" button in "Advanced Search" tab results if "Include titles without downloadable formats" is not enabled

Version 0.2.101 - 2025-02-24 Beta 
 - New: Added columns for series and Wait days to search screen
 - New: Added wait days to the holds tab
 - New: Allows you to download more search results if the number exceeds SEARCH_RESULTS_MAX 
 - New: You can now create 'empty' entries in calibre from the Holds & Search tabs (see https://github.com/sgmoore/libby-calibre-plugin/discussions/3)
 - New: Added option to save and reload search results.
 - New: Added ETA to the hold submenu (see https://github.com/sgmoore/libby-calibre-plugin/issues/7)
 - Fix: Fixed issue with saving width after resizing.
 
 
Version 0.2.0 - 2024-11-04  This version is now considered the official plugin
- Fix: Renamed Download button to 'Open in libbyapp.com' as it no longer downloads anything
- Fix: Amended setup procedure to take a token or sonos setup code.
- New: Added option to create an empty entry in calibre for all loan types.
- Fix: Generates correct Odid reference for audiobooks which fixes https://github.com/ping/libby-calibre-plugin/issues/16

Version 0.1.9.2 - 2024-10-26 Unofficial version 
- Fix: If API calls fail with Forbidden, attempt to fetch a new chip and retry (Credit goes to https://github.com/buske/libby-calibre-plugin)

Version 0.1.9.1 - 2024-09-27 Unofficial version 

Version 0.1.9a - 2024-09-11 Unofficial version 
- Fix: Uses libbyapp.com domain rather than svc.overdrive.com which fixes https://github.com/ping/libby-calibre-plugin/issues/33
- Fix: Applied spicefather's fix for date time formats (see https://github.com/ping/libby-calibre-plugin/pull/17) 

Also includes unreleased changes by ping including the following

- New: Rename a card
- Fix: Use a regex validator instead of input mask for Libby setup code due to wonkiness, ref #14

Version 0.1.9 - 2023-09-19
- Fix: Error on launch for calibre <6.2.0
- New: Option to disable the Magazines tab
- Improve: Convert configuration UI to use tabs so that there is room for more settings in the future

Version 0.1.8 - 2023-09-05
- New: Advance search mode
- New: Simple filter for titles and names in the Loans/Holds/Magazines/Cards tabs
- New: Copy the Libby share link for a book
- New: Verify a card
- New: Generate a setup code (for another device)
- Improve: Display linked identifiers, subjects in Book Details
- Improve: Infrequently changed data like libraries are now cached to give sync a small speed bump
- Improve: Card image in cards tab is not fuzzy anymore
- Fix: Borrowing with a card that has no lending period preference
- Fix: Display of rating in book details
- Fix: Properly update empty book without any identifiers (ref #8)
- Fix: Duplicate condition when finding a book in calibre library
- Fix: Error when library does not have default colours setup (ref #11)

Version 0.1.7 - 2023-08-20
- New: If "Include titles without downloadable formats" is enabled, titles that do not have a downloadable format will be shown. In addition, when the title is chosen for download, the plugin will create an Empty Book
- New: Read with Kindle option is available for loans that are available as Kindle books and not already format-locked
- New: Search tab that provides a basic search function across your libraries
- New: View book details by double-clicking on the row
- New: Cards tab that gives an overview of your linked cards
- New: Custom columns to store borrowed/due dates, and loan type (calibre>=5.35.0)
- New: Renew/place hold for an expiring loan
- New: Display number of available holds in the Holds tab text
- New: Last used tab will be opened by default
- New: Disable borrow button if limits for the card has been reached
- New: Compatible with calibre 5.34.0 and newer
- Improvement: Display hold wait information in status bar
- Improvement: Try to reduce the amount of sensitive data logged
- Improvement: Handle unexpected errors explicitly so that errors popups don't end up behind plugin UI
- Fix: Holds view default sort
- Fix: Display of loans that are due soon

Version 0.1.6 - 2023-07-21
- Fix: Error if loan was sent to Kindle
- Fix: Issue for Windows where window size is not restored properly
- New: Option to disable updating of existing empty books
- New: Indicate if loan is a skip-the-line checkout
- Improvement: Update more book metadata from loan details
- Improvement: Match empty books for update using title/ISBN/ASIN even if OverDrive Link Integration is not enabled
- Improvement: Make UI more keyboard navigable

Version 0.1.5 - 2023-07-15
- New: Option to "Borrow and Download" from the Borrow button for loans/magazines
- New: Edit a hold to suspend or delay delivery
- New: Option to mark books that have been updated with a new format
- New: Option to exclude/include empty books when hiding titles already in library
- Disable Borrow button if a magazine issue is already borrowed
- Generate the `odid` identifier for a new download if user has the  [OverDrive Link plugin](https://www.mobileread.com/forums/showthread.php?t=187919) installed
- Fix title matching for book that has a subtitle
- Fix regression where generated magazines temp files were not being properly deleted
- Fix layout wonkiness
- Localize date values
- Switch to using svg image files for icons, so plugin zip is now smaller

Version 0.1.4 - 2023-07-10
- New: Borrow and cancel holds
- New: Fave magazines to monitor for new issues
- Integration with the [OverDrive Link plugin](https://www.mobileread.com/forums/showthread.php?t=187919): If an existing book has a matching OverDrive link and no formats, the loan download will be added to the book.
- Fix issue with converted `.acsm` downloads not having metadata
- Add option to View in OverDrive
- Sort titles with sort name instead of name
- Colored icons
- Implement loading overlay

Version 0.1.3 - 2023-07-03
- New: View loans in Libby (from context/right-click menu)
- New: Return loans (from context/right-click menu)
- New: Auto tag downloaded books
- Properly display Checkout Date according to preferences
- Increase concurrent loan downloads
- Main loans window is now modal
- Use icons instead of unicode symbols for buttons
- Removed Verbose Logs option from config
- Improved implementation for Download, Refresh buttons
- Detect invalid Libby setup code format early
- Reduced zip file size by removing unneeded translation files

Version 0.1.2 - 2023-07-02
- Plugin now remembers the size of the main loans window

Version 0.1.1 - 2023-07-01
- Plugin no longer locks up while fetching loan data

Version 0.1.0 - 2023-07-01
- First release
