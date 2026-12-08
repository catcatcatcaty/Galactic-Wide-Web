from datetime import datetime, timezone

from disnake import Embed, Colour

from utils.api_wrapper.models import Planet
from utils.dataclasses import Factions
from utils.functions.search_planet_name import search_planet_name_lang
from utils.mixins import EmbedReprMixin


class RegionEmbed(Embed, EmbedReprMixin):
    def __init__(
        self,
        planet: Planet,
        lang_code: str,
        container_json: dict,
    ):
        super().__init__()
        self.set_default_colour(Colour.from_rgb(
                    *(
                        planet.faction.colour
                        if not planet.event
                        else planet.event.faction.colour
                    ),
        ))
        self.add_field(
            f"{planet.faction.emoji} {search_planet_name_lang(planet.names.get(lang_code, planet.name), planet.name)} {planet.exclamations}", "Regions:"
        , inline=False)
        now_seconds = int(datetime.now(tz=timezone.utc).timestamp())
        regions = {}
        for region in sorted(planet.regions.values(), key=lambda x: x.size):
            text_display = []
            title = f"{region.owner.emoji} **{region.names.get(lang_code, region.name)}**"
            if (
                planet.homeworld
                and not region.is_available
                and any(
                    [r for r in planet.regions.values() if r.size > region.size]
                )
            ):
                title = "~~" + title + "~~"
            regions.update({title: ""})
            if region.is_factory:
                text_display.append(
                    f"\n-# {region.emoji} Class {region.size} Megafactory"
                )
            else:
                text_display.append(f"\n-# {region.emoji} {region.type.name.replace('_', ' ').title()}")
            if region.description and len(planet.regions) < 5:
                text_display.append(f"\n-# {region.descriptions[lang_code]}")
            if region.is_available:
                text_display.append(f"\n-# {container_json['heroes']}: **{region.players}** ({region.players / planet.stats.player_count:.2%})")
                health_to_get_from = (
                    planet.max_health
                    if not planet.event
                    else planet.event.max_health
                )
                text_display.append(f"\n{container_json['boost_when_liberated']}: **{(region.max_health * region.damage_multiplier) / health_to_get_from:.2%}**")
                if (
                    region.tracker
                    and region.tracker.change_rate_per_hour > 0
                    and (
                    planet.tracker
                    and planet.tracker.change_rate_per_hour > 0
                    and (
                        region.tracker.complete_time
                        < planet.tracker.complete_time
                    )
                )
                ):
                    percent_at = planet.tracker.percentage_at(
                        region.tracker.complete_time
                    )
                    percent_total = percent_at + (
                            (region.max_health * region.damage_multiplier)
                            / health_to_get_from
                    )
                    text_display.append(f"\n-# *from **{percent_at:.2%}** to **{percent_total:.2%}** at time of liberation!*")
                text_display.append(f"\n{region.health_bar}")
                text_display.append(f"\n`{region.perc:^26,.2%}`")
                if region.tracker and region.tracker.change_rate_per_hour > 0:
                    change = f"{region.tracker.change_rate_per_hour:.2%}/hr"
                    text_display.append(
                        f"\n`{change:^26}`"
                        + f"\n-# {container_json['liberated']} <t:{int(region.tracker.complete_time.timestamp())}:R>"
                    )
            elif region.owner.full_name != "Humans":
                stat_to_use = (
                    container_json["liberation"]
                    if not planet.event
                    else container_json["defence_duration"]
                )
                if region.availability_factor != 1 and (
                        region.availability_factor) > (
                    planet.event.progress
                    if planet.event
                    else 1 - planet.health_perc
                ):
                    text_display.append(container_json["unlocked_when"].format(
                        stat_to_use=stat_to_use,
                        av_factor=f"{region.availability_factor:.0%}",
                    ))
                if planet.event:
                    current_percentage = (
                        now_seconds - planet.event.start_time_datetime.timestamp()
                    ) / (
                        planet.event.end_time_datetime.timestamp()
                        - planet.event.start_time_datetime.timestamp()
                    )
                    region_avail_timestamp = int(
                        now_seconds
                        + (
                            (
                            (region.availability_factor - current_percentage)
                            / (1 - current_percentage)
                            )
                                * (
                                planet.event.end_time_datetime.timestamp()
                                - now_seconds
                                )
                        )
                    )
                    text_display.append(f"\n-# <t:{region_avail_timestamp}:R>")
            regions.update({title: "".join(text_display)})
        for k, v in regions.items():
            self.add_field(k, v, inline=False)