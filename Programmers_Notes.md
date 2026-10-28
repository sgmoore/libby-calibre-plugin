
## Notes for Programmers

#### Differences between Basic Search and Advanced Search

Before delving into the code, I thought the only difference between these two searches was that the later give finer control over the search criteria, but it turns out they use different api calls and return slightly different results. For example isOwned is included in the advanced search results, but not in the basic search results.

What this means is that if you make changes to read some of the information returned from the library searches, you need to make sure that the information is available from both searches.

## Libby Tags

There is code relating to tags, but it does not appear to be used.
Unfortunately tag is used in calibre, when searching for tag does not distinguish between libby and calibre tags

# Inconsistencies
When you retrieve a list of tagged books, it returns informatiob including the following
    titleId     : int

    websiteId	: int   #


    cardId	    : str

    createTime	: int  # epoch milliseconds, as returned by the API
    titleFormat	: str

    sortTitle	: str
    sortAuthor	: str