from typing import List

from disnake import Colour, Embed

from utils.api_wrapper.models import Planet
from utils.dataclasses import Subfaction
from utils.dataclasses.SubfactionsChangeJson import SubfactionsChangesJson
from utils.emojis import Emojis
from utils.mixins import EmbedReprMixin


class subfactions_changes_embed(Embed, EmbedReprMixin):
    def __init__(
        self,
        subfaction: Subfaction,
        removed_planets: List[int],
        added_planets: List[int],
        json: SubfactionsChangesJson,
        planets: dict[int, Planet]
    ):
        self.json = json
        super().__init__(
        color=Colour.from_rgb(*subfaction.faction.colour),
        title= f"{self.json.container['title']} {Emojis.Decoration.alert_icon}"
        )
        added_planets_text = ""
        removed_planets_text = ""
        if removed_planets:
            for planet in removed_planets:
                removed_planets_text += f"\n{self.json.container['removed_on']} {planets.get(planet).name} {planets.get(planet).faction.emoji}"
            self.add_field(f"{subfaction.eng_name} {subfaction.emoji}", f"{removed_planets_text}!")
        if added_planets:
            for planet in added_planets:
                added_planets_text += f"\n{self.json.container['added_on']} {planets.get(planet).name} {planets.get(planet).faction.emoji}"
            self.add_field(f"{subfaction.eng_name} {subfaction.emoji}", f"{added_planets_text}!")