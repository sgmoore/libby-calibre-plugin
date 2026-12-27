How do I get an authorization token or setup-code?

## Setup Code

*Warning this method may no longer work.*  Recently several users have reported that this method did not work for them.

There are several options to generate a setup code on the libbyapp website or in the libby app on your phone/tablet. One such method is described as connecting to sonos speakers.
If you have a code, you can try entering in the plugin.

## Authorization Token

Technical users will be able to extract the token from their browser when they are logged into libbyapp.com by using the browser's developer tools. The token can be found in two places:
   1. The browser's local storage, under the key "dewey:sentry.identity"
   2. The "Authorization: Bearer ..." header sent to the Libby API 

Note the code is very long (hundreds of characters long)

*Unfortunately the instructions for using developer tools vary per browser so  are outside the scope of this document.*




