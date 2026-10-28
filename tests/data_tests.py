from pathlib import Path
from typing import TYPE_CHECKING
from dataclasses import dataclass
from typing import List, Optional
import json



if TYPE_CHECKING :
    from tools.decorators import check_type
    from data.from_dict import from_dict
    from data.tags_classes import LibbyTagsRoot, LibbyTag, LibbyTagging, Behaviors, LibbyTagsClass
    from utils import SimpleCache

else :
    from calibre_plugins.overdrive_libby.tools.decorators import check_type
    from calibre_plugins.overdrive_libby.data.from_dict import from_dict
    from calibre_plugins.overdrive_libby.data.tags_classes import LibbyTagsRoot, LibbyTag, LibbyTagging, Behaviors, LibbyTagsClass
    from calibre_plugins.overdrive_libby.utils import SimpleCache



from all import RunnableTests

class _DataTests(RunnableTests):

    def test_parse_person(self):
  

        # For forward refs, update annotations (required before using from_dict)
        Person.__annotations__['spouse'] = Optional[Person]

        # Example usage
        json_text = '''
        {
        "name": "Alice",
        "age": 30,
        "address": {"street": "1 Main St", "city": "Townsville", "postcode": "12345"},
        "tags": ["friend", "colleague"],
        "spouse": {
            "name": "Bob",
            "age": 32,
            "address": {"street": "2 Side Ave", "city": "Townsville"}
        }
        }
        '''

        data = json.loads(json_text)
        alice = from_dict(Person, data)

        self.assertEqual("Alice", alice.name)

    def test_tags_json(self) :
        filename = 'C:\\Users\\Stephen\\Downloads\\AudioDownloads\\LP32\\vandal.libbyapp.com\\0012-_tags_tolerate=204.json'

        with open(filename, 'r') as file:
            json_str = file.read()
        
            tr = LibbyTagsClass.parse_json(json_str)
            LibbyTagsClass.initialised = True

            # Verifies the whole tree recursively (not just the top-level object) -
            # e.g. that tr.tags is a List[LibbyTag] and not a list of raw dicts.
            self.assertTrue(check_type(tr, LibbyTagsRoot), "Parsed result does not match the LibbyTagsRoot shape")

            self.assertTrue(tr.tags, "Expected at least one tag to be parsed")
            self.assertTrue(all(isinstance(t, LibbyTag) for t in tr.tags))
            self.assertTrue(all(isinstance(t.behaviors, Behaviors) for t in tr.tags))
            self.assertTrue(all(isinstance(tg, LibbyTagging) for t in tr.tags for tg in t.taggings))

            # print("Tags Result:")

            # from dataclasses import asdict
            # from pprint import pprint

            # pprint(asdict(tr))

            # print()
            # print(f'Loaded {tr.totalTags} of {tr.totalTaggings}')
            # print(f'type of tags = {type(tr.tags)}')


    def test_LibbyTagsClass_timing(self) :
        from timeit import default_timer as timer
        start = timer()
        path = Path("C:\\Users\\Stephen\\AppData\\Roaming\\calibre\\plugins\\overdrive_libby.tags.json")
        cache = SimpleCache(persist_to_path=path, cache_age_days=9999)    
        
        raw_cached_tags = cache.get('tags')    
        seconds1 = (timer() - start)
        print(f"Loading from file took = {seconds1:>9.4f}")
       
        if raw_cached_tags :             
            start = timer()
            LibbyTagsClass.set_root_from_dict(raw_cached_tags)
            seconds2 = (timer() - start)
            print(f"LibbyTagsClass    took = {seconds2:>9.4f}")
            self.assertLessEqual(seconds2 , seconds1*100)    
        



# Example dataclasses
@dataclass
class Address:
    street: str
    city: str
    postcode: Optional[str] = None

@dataclass
class Person:
    name: str
    age: int
    address: Address
    tags: Optional[List[str]] = None
    spouse: Optional['Person'] = None  # forward ref example
    sex: str = '?'
