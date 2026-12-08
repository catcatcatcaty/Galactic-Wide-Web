def search_planet_name(name: str) -> str:
    return f"[**{name}**](<https://helldivers.wiki.gg/wiki/Special:Search?search={name.replace(' ', '_')}>)"

def search_planet_name_lang(lang_name: str, name: str) -> str:
    return f"[**{lang_name}**](<https://helldivers.wiki.gg/wiki/Special:Search?search={name.replace(' ', '_')}>)"