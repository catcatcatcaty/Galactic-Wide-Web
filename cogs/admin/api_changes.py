from datetime import time, datetime, timezone
from typing import List

from disnake import Embed
from disnake.ext.commands import Cog
from disnake.ext.tasks import loop
from disnake.ui import Container, TextDisplay
from utils.api_wrapper.models import GalacticWarEffect
from utils.bot import GalacticWideWebBot
from utils.dataclasses import PlanetFeatures, Subfactions
from utils.emojis import Emojis
from utils.functions.search_planet_name import search_planet_name


class FieldWrapper:
    title: str
    value: str
    def __init__(self, title: str, value: str):
        self.title = title
        self.value = value

    def __str__(self):
        return f"{self.title} : {self.value}"

def gwe_api_change_format(gwe: GalacticWarEffect) -> str:
    content = f"**{gwe.id}** - {gwe.effect_description['simplified_name']}"

    if gwe.name is not None:
        content += f"\n-# Name: {gwe.name}"
    if gwe.short_description is not None:
        content += f"\n-# Short Description: {gwe.short_description}"
    if gwe.long_description is not None:
        content += f"\n-# Longer Description: {gwe.long_description}"
    if gwe.fluff_description is not None:
        content += f"\n-# Fluff Description: {gwe.fluff_description}"
    if gwe.resource is not None:
        content += f"\n-# Resource: {gwe.resource}"

    if (feature := PlanetFeatures.all.get(gwe.id)) is not None:
        content += f"\n-# **{feature.name}** {feature.emoji}"

    if gwe.effect_type == 71:
        if (
            subfaction := next(
                (sf for sf in Subfactions._all if sf.token_effect_id == gwe.id), None
            )
        ) is not None:
            content += f"\n-# Enemy: **{subfaction.eng_name}** {subfaction.emoji}"

    if gwe.found_enemy is not None:
        if (
            subfaction := next(
                (
                    sf
                    for sf in Subfactions._all
                    if sf.resource_hash == gwe.resource_hash
                    or sf.token_effect_id == gwe.id
                ),
                None,
            )
        ) is not None:
            content += f"\n-# Enemy: **{subfaction.eng_name}** {subfaction.emoji}"
        else:
            content += f"\n-# Enemy: **{gwe.found_enemy}**"

    if gwe.found_stratagem is not None and gwe.found_stratagem not in content:
        content += f"\n-# Stratagem: **{gwe.found_stratagem}**"

    if gwe.stratagem_category is not None:
        content += f"\n-# Stratagem Category: **{gwe.stratagem_category}**"

    if gwe.found_booster is not None and gwe.found_booster not in content:
        content += f"\n-# Booster: **{gwe.found_booster}**"

    if gwe.count is not None:
        count = "Count" if gwe.effect_type != 32 else "Uses per mission"
        amount = f"{gwe.count}"
        if gwe.count == 0:
            amount = "Infinite"
        content += f"\n-# {count}: **{amount}**"
    if gwe.percent is not None:
        percent = gwe.percent
        match gwe.effect_type:
            case 1 | 72:
                percent -= 100
        content += f"\n-# Percent: **{percent:+,}%**"

    return content


class APIChangesCog(Cog):
    def __init__(self, bot: GalacticWideWebBot) -> None:
        self.bot = bot

    def cog_load(self) -> None:
        if not self.api_changes.is_running():
            self.api_changes.start()
            self.bot.loops.append(self.api_changes)

    def cog_unload(self) -> None:
        if self.api_changes.is_running():
            self.api_changes.cancel()
        if self.api_changes in self.bot.loops:
            self.bot.loops.remove(self.api_changes)

    @loop(
        time=[time(hour=j, minute=i, second=15) for j in range(24) for i in range(60)]
    )
    async def api_changes(self) -> None:
        aic_check_start = datetime.now(tz=timezone.utc)
        if not self.bot.ready:
            self.bot.logger.warning("api_changes loop | the bot isn't ready")
            return
        if self.bot.data.previous_data is None:
            self.bot.logger.warning("api_changes loop | previous data is missing")
            return
        total_changes = []
        current_data = self.bot.data.formatted_data
        previous_data = self.bot.data.previous_data

        # Global Resources
        # New resources
        if (
            new_global_resources := [
                i
                for i in current_data.global_resources
                if i not in previous_data.global_resources
            ]
        ) != []:
            for gr in new_global_resources:
                self.bot.logger.info(f"api_changes | New Global Resource: {gr}")
                total_changes.append(FieldWrapper(f"GLOBAL RESOURCE ADDED {Emojis.Decoration.alert_icon}", f"```json\n{gr}\n```"))

        # Removed resources
        if (
            removed_global_resources := [
                i
                for i in previous_data.global_resources
                if i not in current_data.global_resources
            ]
        ) != []:
            for gr in removed_global_resources:
                self.bot.logger.info(f"api_changes | Removed Global Resource: {gr}")
                total_changes.append(FieldWrapper(f"GLOBAL RESOURCE REMOVED {Emojis.Decoration.alert_icon}", f"```json\n{gr}\n```"))

        # Changes to resources
        for gr in [
            i
            for i in current_data.global_resources
            if i in previous_data.global_resources
        ]:
            previous_resource = next(
                (pgr for pgr in previous_data.global_resources if pgr == gr)
            )

            # Galactic resource max value changes
            if gr.max_value != previous_resource.max_value:
                self.bot.logger.info(
                    f"api_changes | Global Resource max value changed: {gr.name} - {previous_resource.max_value} -> {gr.max_value}")
                total_changes.append(FieldWrapper(f"{gr.name} MAX AMOUNT CHANGED {Emojis.Decoration.alert_icon}", f"\n-# **{previous_resource.max_value:,}** {Emojis.Stratagems.right} **{gr.max_value:,}** \n-# **{gr.max_value - previous_resource.max_value:+,}**"))

        # Global Resources END

        # Galactic War Effects
        # New effects
        new_effects = current_data.war_effects.keys() - previous_data.war_effects.keys()
        removed_effects = previous_data.war_effects.keys() - current_data.war_effects.keys()
        common_effects = current_data.war_effects.keys() & previous_data.war_effects.keys()

        # Added effects
        if len(new_effects) != 0:
            for gwe_id in new_effects:
                self.bot.logger.info(f"api_changes | New Galactic Effect: {gwe_id}")
                gwe = current_data.war_effects[gwe_id]
                total_changes.append(FieldWrapper(f"NEW GALACTIC EFFECT ✅ {Emojis.Decoration.alert_icon}", f"{gwe_api_change_format(gwe)}"))

        # Removed effects
        if len(removed_effects) != 0:
            for gwe_id in removed_effects:
                self.bot.logger.info(f"api_changes | Removed Galactic Effect: {gwe_id}")
                gwe = current_data.war_effects[gwe_id]
                total_changes.append(FieldWrapper(f"REMOVED GALACTIC EFFECT ❌ {Emojis.Decoration.alert_icon}", f"{gwe_api_change_format(gwe)}"))

        # Changes to effects
        for effect_id in common_effects:
            effect = current_data.war_effects[effect_id]
            previous_effect = previous_data.war_effects[effect_id]
            previous_text = gwe_api_change_format(previous_effect)
            current_text = gwe_api_change_format(effect)
            if previous_text != current_text:
                self.bot.logger.info(
                    f"api_changes | Changed Galactic Effect: {effect_id} - {previous_effect.values_list} -> {effect.values_list}"
                )
                total_changes.append(FieldWrapper(f"EFFECT CHANGED {Emojis.Decoration.alert_icon}",
                    f"{previous_text} "
                          f"\n{Emojis.Stratagems.down} "
                          f"\n{current_text}")
                )

        # Galactic War Effects END

        # Endpoint Items
        new_items = current_data.organised_items.keys() - previous_data.organised_items.keys()
        removed_items = previous_data.organised_items.keys() - current_data.organised_items.keys()
        common_items = current_data.organised_items.keys() & previous_data.organised_items.keys()

        # New items
        for item_id in new_items:
            item = current_data.organised_items[item_id]
            self.bot.logger.info(f"api_changes | New Endpoint Item: {item_id}")
            total_changes.append(FieldWrapper(f"NEW ITEM ✅ {Emojis.Decoration.alert_icon}",
                f"Name: **{item.name or f'Unknown Item {item.mix_id}'}**"
                      f"\n-# Type: **{item.category.name.replace('_', ' ')}**"
                      f"\n-# Required level: **{item.required_level or 'Any'}**")
            )

        # Removed items
        for item_id in removed_items:
            item = previous_data.organised_items[item_id]
            self.bot.logger.info(f"api_changes | Removed Endpoint Item: {item_id}")
            total_changes.append(FieldWrapper(f"REMOVED ITEM ❌ {Emojis.Decoration.alert_icon}",
                f"Name: **{item.name or f'Unknown Item {item.mix_id}'}**"
                      f"\n-# Type: **{item.category.name.replace('_', ' ')}**"
                      f"\n-# Required level: **{item.required_level or 'Any'}**")
            )

        # Changes to items
        for item_id in common_items:
            item = current_data.organised_items[item_id]
            previous_item = previous_data.organised_items[item_id]

            # Item price changes
            if item.buy_price != previous_item.buy_price:
                self.bot.logger.info(
                    f"api_changes | Changed Endpoint Item Buy Price: {item.mix_id} - {previous_item.buy_price} -> {item.buy_price}"
                )
                previous_currencies = (
                    "\n".join(
                        [
                            f"-# **{i[0].name or i[0].mix_id}** x **{i[1]:,}**"
                            for i in previous_item.buy_items
                        ]
                    )
                    or "-# **N/A**"
                )
                new_currencies = (
                    "\n".join(
                        [
                            f"-# **{i[0].name or i[0].mix_id}** x **{i[1]:,}**"
                            for i in item.buy_items
                        ]
                    )
                    or "-# **N/A**"
                )
                total_changes.append(FieldWrapper(f"{item.category.name.replace('_', ' ')} {item.name or item.mix_id} PRICE CHANGED {Emojis.Decoration.alert_icon}",
                    f"{previous_currencies}"
                          f"\n{Emojis.Stratagems.down}"
                          f"\n{new_currencies}")
                )

            # Item required level changes
            if item.required_level != previous_item.required_level:
                self.bot.logger.info(
                    f"api_changes | Changed Endpoint Item Required Level: {item.mix_id} - {previous_item.required_level} -> {item.required_level}"
                )
                total_changes.append(FieldWrapper(f"{item.category.name.replace('_', ' ')} {item.name or item.mix_id} REQUIRED LEVEL CHANGED {Emojis.Decoration.alert_icon}",
                    f"-# Level **{previous_item.required_level}**"
                          f"\n{Emojis.Stratagems.down}"
                          f"\n-# Level **{item.required_level}**")
                )

        # Endpoint Items END

        # Assignments
        for assignment in current_data.assignments.get("en", []):
            previous_assignment = next(
                (
                    a
                    for a in previous_data.assignments.get("en", [])
                    if a.id == assignment.id
                ),
                None,
            )
            if previous_assignment is None:
                continue

            # Assignment rewards changes
            if assignment.rewards != previous_assignment.rewards:
                self.bot.logger.info(
                    f"api_changes | Changed Assignment Rewards: {assignment.id} - {previous_assignment.rewards} -> {assignment.rewards}"
                )
                prev_rewards = "\n".join([f"{i}" for i in previous_assignment.rewards])
                curr_rewards = "\n".join([f"{i}" for i in assignment.rewards])
                total_changes.append(FieldWrapper(f"CHANGE TO '{assignment.title}' REWARD(S) {Emojis.Decoration.alert_icon}",
                    f"-# **{prev_rewards}**"
                          f"\n{Emojis.Stratagems.down}"
                          f"\n-# **{curr_rewards}**")
                )

            # Task changes
            for index, (prev_task, curr_task) in enumerate(
                zip(previous_assignment.tasks, assignment.tasks), start=1
            ):
                # Task target amount changes
                if prev_task.goal != curr_task.goal:
                    self.bot.logger.info(
                        f"api_changes | Changed Task Target: {assignment.id} - {prev_task.goal} -> {curr_task.goal}"
                    )
                    total_changes.append(FieldWrapper(f"CHANGE TO TARGET OF TASK #{index} FOR '{assignment.title}' {Emojis.Decoration.alert_icon}",
                        f"-# **{prev_task.goal:,}** {Emojis.Stratagems.right} **{curr_task.goal:,}**"
                              f"\n-# {(curr_task.goal - prev_task.goal):+,}")
                    )

        # Assignments END

        # Planets
        new_planets = current_data.planets.keys() - previous_data.planets.keys()
        removed_planets = previous_data.planets.keys() - current_data.planets.keys()
        common_planets = current_data.planets.keys() & previous_data.planets.keys()

        # New planets
        for planet_index in new_planets:
            planet = current_data.planets[planet_index]
            self.bot.logger.info(
                f"api_changes | New Planet: #{planet.index} {planet.name}"
            )
            total_changes.append(FieldWrapper(f"**NEW PLANET** {Emojis.Decoration.alert_icon}", f"Planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}"))

        # Removed planets
        for planet_index in removed_planets:
            planet = previous_data.planets[planet_index]
            self.bot.logger.info(
                f"api_changes | Removed Planet: #{planet.index} {planet.name}"
            )
            total_changes.append(FieldWrapper(f"**REMOVED PLANET** {Emojis.Decoration.alert_icon}", f"Planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}"))

        # Planet changes
        for planet_id in common_planets:
            planet = current_data.planets[planet_id]
            previous_planet = previous_data.planets[planet_id]

            # Planet movement
            if planet.position != previous_planet.position:
                self.bot.logger.info(
                    f"api_changes | Changed Planet Position: {planet.index} {planet.name} - {previous_planet.position} -> {planet.position}"
                )
                total_changes.append(FieldWrapper(f"Map location change on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}",
                    f"-# **{previous_planet.position['x']}, {previous_planet.position['y']}**"
                          f"\n{Emojis.Stratagems.down}"
                          f"\n-# **{planet.position['x']}, {planet.position['y']}**"
                          f"\n-# ({(planet.position['x'] - (previous_planet.position['x'])):+.8f}, {(planet.position['y'] - (previous_planet.position['y'])):+.8f})"))

            # Planet waypoint changes
            if planet.waypoints != previous_planet.waypoints:
                for waypoint in previous_planet.waypoints:
                    way_planet = current_data.planets.get(waypoint)
                    way_planet_name = (
                        way_planet.name
                        if way_planet is not None
                        else f"Unknown Planet #{waypoint}"
                    )
                    # waypoint removed
                    if waypoint not in planet.waypoints:
                        self.bot.logger.info(
                            f"api_changes | Removed Planet Waypoint: {planet.index} {planet.name} - {waypoint}"
                        )
                        total_changes.append(FieldWrapper(f"Waypoint removed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"-# ~~{way_planet_name}~~"))
                for waypoint in planet.waypoints:
                    way_planet = current_data.planets.get(waypoint)
                    way_planet_name = (
                        way_planet.name
                        if way_planet is not None
                        else f"Unknown Planet #{waypoint}"
                    )
                    # waypoint added
                    if waypoint not in previous_planet.waypoints:
                        self.bot.logger.info(
                            f"api_changes | New Planet Waypoint: {planet.index} {planet.name} - {waypoint}"
                        )
                        total_changes.append(FieldWrapper(f"Waypoint added on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"-# **++{way_planet_name}**"))

            # Planet max health changes
            if planet.max_health != previous_planet.max_health:
                self.bot.logger.info(
                    f"api_changes | Changed Planet Max Health: {planet.index} {planet.name} - {previous_planet.max_health} -> {planet.max_health}"
                )
                total_changes.append(FieldWrapper(f"Max health changed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}",
                    f"-# **{previous_planet.max_health:,}** {Emojis.Stratagems.right} **{planet.max_health:,}**"
                          f"\n-# ({(planet.max_health - previous_planet.max_health):+,})"))

            # Planet faction changes
            if planet.faction != previous_planet.faction:
                self.bot.logger.info(
                    f"api_changes | Changed Planet Faction: {planet.index} {planet.name} - {previous_planet.faction.full_name} -> {planet.faction.full_name}"
                )
                total_changes.append(FieldWrapper(f"Owner has changed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"{previous_planet.faction.emoji} {Emojis.Stratagems.right} {planet.faction.emoji}"))

            # Planet regen changes
            if planet.regen_perc_per_hour != previous_planet.regen_perc_per_hour:
                self.bot.logger.info(
                    f"api_changes | Changed Planet Regen: {planet.index} {planet.name} - {previous_planet.regen_perc_per_hour:.2%} -> {planet.regen_perc_per_hour:.2%}"
                )
                total_changes.append(FieldWrapper(f"Regen has changed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}",
                f"-# **{previous_planet.regen_perc_per_hour:+.2%}**/hr {Emojis.Stratagems.right} **{planet.regen_perc_per_hour:+.2%}**/hr"
                      f"\n-# ({planet.regen_perc_per_hour - previous_planet.regen_perc_per_hour:+.2%})"))

            # Planet DSS presence changes
            if planet.dss_in_orbit and not previous_planet.dss_in_orbit:
                self.bot.logger.info(
                    f"api_changes | Changed Planet DSS Presence: {planet.index} {planet.name} - {previous_planet.dss_in_orbit} -> {planet.dss_in_orbit}"
                )
                total_changes.append(FieldWrapper(f"DSS presence has changed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", "DSS is **now in orbit** ✅"))
            elif previous_planet.dss_in_orbit and not planet.dss_in_orbit:
                self.bot.logger.info(
                    f"api_changes | Changed Planet DSS Presence: {planet.index} {planet.name} - {previous_planet.dss_in_orbit} -> {planet.dss_in_orbit}"
                )
                total_changes.append(FieldWrapper(f"DSS presence has changed on planet#{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", "DSS is **no longer in orbit** ❌"))

            # Planet effects
            new_effects = planet.effect_ids - previous_planet.effect_ids
            removed_effects = previous_planet.effect_ids - planet.effect_ids

            # New planet effects
            if new_effects != set():
                for effect_id in new_effects:
                    self.bot.logger.info(
                        f"api_changes | New Planet Effect: {planet.index} {planet.name} - {effect_id}"
                    )
                    new_effect = current_data.war_effects[effect_id]
                    total_changes.append(FieldWrapper(f"Effect __added__ ✅ to planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"{gwe_api_change_format(new_effect)}"))

            # Removed planet effects
            if removed_effects != set():
                for effect_id in removed_effects:
                    self.bot.logger.info(
                        f"api_changes | Removed Planet Effect: {planet.index} {planet.name} - {effect_id}"
                    )
                    previous_effect = previous_data.war_effects[effect_id]
                    total_changes.append(FieldWrapper(f"Effect __removed__ ❌ from planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"{gwe_api_change_format(previous_effect)}"))

            # Planet sector changes
            if planet.sector != previous_planet.sector:
                self.bot.logger.info(
                    f"api_changes | Changed Planet Sector: {planet.index} {planet.name} - {previous_planet.sector} -> {planet.sector}"
                )
                total_changes.append(FieldWrapper(f"Sector has changed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"-# **{previous_planet.sector}** {Emojis.Stratagems.right} **{planet.sector}**"))

            # Planet region presence changes
            if planet.regions != previous_planet.regions:
                for index, region in previous_planet.regions.items():
                    curr_region = planet.regions.get(index)
                    curr_region_name = (
                        curr_region.name
                        if curr_region is not None
                        else f"Unknown Region #{index}"
                    )
                    # Region removed
                    if index not in planet.regions:
                        self.bot.logger.info(
                            f"api_changes | Removed Planet Region: {planet.index} {planet.name} - {index} {region.name}"
                        )
                        total_changes.append(FieldWrapper(f"Region removed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"-# ~~{curr_region_name}~~"))
                for index, region in planet.regions.items():
                    curr_region = planet.regions.get(index)
                    curr_region_name = (
                        curr_region.name
                        if curr_region is not None
                        else f"Unknown Region #{index}"
                    )
                    # Region added
                    if index not in previous_planet.regions:
                        self.bot.logger.info(
                            f"api_changes | New Planet Region: {planet.index} {planet.name} - {index} {region.name}"
                        )
                        total_changes.append(FieldWrapper(f"Region added on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"-# **++{curr_region_name}**"))

            # Planet name changes
            if planet.name != previous_planet.name:
                self.bot.logger.info(
                    f"api_changes | Changed Planet Name: {planet.index} {planet.name} - {previous_planet.name} -> {planet.name}"
                )
                total_changes.append(FieldWrapper(f"Name has changed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"-# **{previous_planet.name}** {Emojis.Stratagems.right} **{planet.name}**"))

            # Planet alt name changes
            if planet.alt_name != previous_planet.alt_name:
                self.bot.logger.info(
                    f"api_changes | Changed Planet Alt Name: {planet.index} {planet.name} - {previous_planet.alt_name} -> {planet.alt_name}"
                )
                total_changes.append(FieldWrapper(f"Alternative name has changed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"-# **{previous_planet.alt_name}** {Emojis.Stratagems.right} **{planet.alt_name}**"))

            # Planet biome changes
            if planet.biome != previous_planet.biome:
                self.bot.logger.info(
                    f"api_changes | Changed Planet Biome: {planet.index} {planet.name} - {previous_planet.biome} -> {planet.biome}"
                )
                total_changes.append(FieldWrapper(f"Biome has changed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"-# **{previous_planet.biome}** {Emojis.Stratagems.right} **{planet.biome}**"))

            # Planet alt biome changes
            if planet.alt_biome != previous_planet.alt_biome:
                self.bot.logger.info(
                    f"api_changes | Changed Planet Alt Biome: {planet.index} {planet.name} - {previous_planet.alt_biome} -> {planet.alt_biome}"
                )
                total_changes.append(FieldWrapper(f"Alternative biome has changed on planet #{planet.index} {search_planet_name(planet.name)} {planet.faction.emoji}{planet.exclamations}", f"-# **{previous_planet.alt_biome}** {Emojis.Stratagems.right} **{planet.alt_biome}**"))

            # Region changes
            for id, region in planet.regions.items():
                previous_region = previous_planet.regions.get(id)
                if previous_region is None:
                    continue

                # Region owner changes
                if region.owner != previous_region.owner:
                    self.bot.logger.info(
                        f"api_changes | Changed Region Owner: {planet.name} Region #{region.index} {region.name} - {previous_region.owner.full_name} -> {region.owner.full_name}"
                    )
                    total_changes.append(FieldWrapper(f"Planet #{planet.index} {search_planet_name(planet.name)} Region #{region.index} {region.name} {region.emoji} {region.owner.emoji} owner has changed", f"{previous_region.owner.emoji} {Emojis.Stratagems.right} {region.owner.emoji}"))

                # Region type changes
                if region.type != previous_region.type:
                    prev_type = (
                        f"Class {previous_region.size} Megafactory"
                        if previous_region.is_factory
                        else previous_region.type.name.replace("_", " ")
                    )
                    curr_type = (
                        f"Class {region.size} Megafactory"
                        if region.is_factory
                        else region.type.name.replace("_", " ")
                    )
                    self.bot.logger.info(
                        f"api_changes | Changed Region Type: {planet.name} Region #{region.index} {region.name} - {prev_type} -> {curr_type}"
                    )
                    total_changes.append(FieldWrapper(f"Planet #{planet.index} {search_planet_name(planet.name)}w Region #{region.index} {region.name} {region.emoji} {region.owner.emoji} type has changed",
                        f"{previous_region.emoji} **{prev_type}**"
                              f"\n{Emojis.Stratagems.down}"
                              f"\n{region.emoji} **{curr_type}**"))

                # Region regen changes
                if region.regen_perc_per_hour != previous_region.regen_perc_per_hour:
                    self.bot.logger.info(
                        f"api_changes | Changed Region Regen: {planet.name} Region #{region.index} {region.name} - {previous_region.regen_perc_per_hour:.2%} -> {region.regen_perc_per_hour:.2%}"
                    )
                    total_changes.append(FieldWrapper(f"Planet #{planet.index} {search_planet_name(planet.name)} Region #{region.index} {region.name} {region.emoji} {region.owner.emoji} regen has changed",
                        f"**{previous_region.regen_perc_per_hour:.2%}** {Emojis.Stratagems.right} **{region.regen_perc_per_hour:.2%}**"
                              f"\n-# ({region.regen_perc_per_hour - previous_region.regen_perc_per_hour:+.2%})"))

                # Region availability changes
                if region.is_available != previous_region.is_available:
                    self.bot.logger.info(
                        f"api_changes | Changed Region Availability: {planet.name} Region #{region.index} {region.name} - {previous_region.is_available} -> {region.is_available}"
                    )
                    total_changes.append(FieldWrapper(f"Planet #{planet.index} {search_planet_name(planet.name)} Region #{region.index} {region.name} {region.emoji} {region.owner.emoji} availability has changed", "Is **now available** ✅" if region.is_available else "Is **no longer available** ❌"))

                # Region availability factor changes
                factor_change = region.availability_factor - previous_region.availability_factor
                if factor_change > 0.02 or  factor_change < -0.02:
                    self.bot.logger.info(
                        f"api_changes | Changed Region Availability Factor: {planet.name} Region #{region.index} {region.name} - {previous_region.availability_factor} -> {region.availability_factor}"
                    )
                    total_changes.append(FieldWrapper(f"Planet #{planet.index} {search_planet_name(planet.name)} Region #{region.index} {region.name} {region.emoji} {region.owner.emoji} availability factor has changed",
                        f"**{previous_region.availability_factor:.2%}** {Emojis.Stratagems.right} **{region.availability_factor:.2%}**"
                              f"\n-# ({region.availability_factor - previous_region.availability_factor:+.2%})"))

                # Region damage multiplier changes
                if region.damage_multiplier != previous_region.damage_multiplier:
                    self.bot.logger.info(
                        f"api_changes | Changed Region Damage Mult: {planet.name} Region #{region.index} {region.name} - {previous_region.damage_multiplier} -> {region.damage_multiplier}"
                    )
                    total_changes.append(FieldWrapper(f"Planet #{planet.index} {search_planet_name(planet.name)} Region #{region.index} {region.name} {region.emoji} {region.owner.emoji} Damage multiplier has changed",
                            f"**{previous_region.damage_multiplier:.2}x** {Emojis.Stratagems.right} **{region.damage_multiplier}x**"
                                  f"\n-# ({region.damage_multiplier - previous_region.damage_multiplier:+.2}x)"))
        # planets END

        # Control Center
        eng_curr_cc = current_data.control_centre.get("en")
        eng_prev_cc = previous_data.control_centre.get("en")
        if None not in (eng_curr_cc, eng_prev_cc):
            for episode in eng_curr_cc.episodes:
                previous_episode = next(
                    (pep for pep in eng_prev_cc.episodes if pep.id == episode.id), None
                )

                # New campaigns
                if previous_episode is None:
                    self.bot.logger.info(f"api_changes | New Campaign: {episode}")
                    total_changes.append(FieldWrapper(f"NEW CAMPAIGN '{episode.title}' {episode.faction.emoji}{Emojis.Decoration.alert_icon}",
                        f"-# {episode.description}"
                              f"\n-# Rewards: {episode.rewards}")
                    )
                    continue

                # Campaign faction changes
                if episode.faction != previous_episode.faction:
                    self.bot.logger.info(
                        f"api_changes | Changed Campaign Faction: {episode.title} - {episode.faction.full_name} -> {previous_episode.faction.full_name}"
                    )
                    total_changes.append(FieldWrapper(f"CAMPAIGN '{episode.title}' FACTION CHANGE {episode.faction.emoji}{Emojis.Decoration.alert_icon}",
                        f"{previous_episode.faction.emoji} {Emojis.Stratagems.right} {episode.faction.emoji}")
                    )

                # Campaign status changes
                if episode.status != previous_episode.status:
                    self.bot.logger.info(
                        f"api_changes | Changed Campaign Status: {episode.title} - {episode.status} -> {previous_episode.status}"
                    )
                    total_changes.append(FieldWrapper(f"CAMPAIGN '{episode.title}' STATUS CHANGE {episode.faction.emoji}",
                        f"**{previous_episode.status.name.replace('_', ' ')}** {Emojis.Stratagems.right} **{episode.status.name.replace('_', ' ')}**")
                    )

                # Removed phases
                if (
                    removed_phases := [
                        p for p in previous_episode.phases if p not in episode.phases
                    ]
                ) != []:
                    self.bot.logger.info(
                        f"api_changes | Removed Campaign Phase(s): {episode.title} - {[p.outro_title or p.intro_title for p in removed_phases]}"
                    )
                    removed_phases_text = "\n".join(
                        [
                            (
                                f"**{p.outro_title or p.intro_title}**"
                                f"\n-# Reward(s): `{p.rewards}`"
                            )
                            for p in removed_phases
                        ]
                    )
                    total_changes.append(FieldWrapper(f"PHASES REMOVED FROM CAMPAIGN '{episode.title}' {episode.faction.emoji}{Emojis.Decoration.alert_icon}",
                        f"{removed_phases_text}")
                    )

                # Campaign Phase presence changes
                # New phases
                if (
                    new_phases := [
                        p for p in episode.phases if p not in previous_episode.phases
                    ]
                ) != []:
                    self.bot.logger.info(
                        f"api_changes | New Campaign Phase(s): {episode.title} - {[p.outro_title or p.intro_title for p in new_phases]}"
                    )
                    new_phases_text = "\n".join(
                        [
                            (f"**{p.intro_title}**" f"\n-# Reward(s): `{p.rewards}`")
                            for p in new_phases
                        ]
                    )
                    total_changes.append(FieldWrapper(f"CAMPAIGN '{episode.title}' HAS NEW PHASE(S) {episode.faction.emoji}{Emojis.Decoration.alert_icon}",
                        f"{new_phases_text}")
                    )

                # Campaign Reward changes
                if episode.rewards != previous_episode.rewards:
                    self.bot.logger.info(
                        f"api_changes | Changed Campaign Rewards: {episode.title} - {previous_episode.rewards} -> {episode.rewards}"
                    )
                    total_changes.append(FieldWrapper(f"CAMPAIGN '{episode.title}' REWARDS CHANGE {Emojis.Decoration.alert_icon}",
                        f"**{previous_episode.rewards}**"
                              f"\n{Emojis.Stratagems.down}"
                              f"\n**{episode.rewards}**")
                    )

                # Phase changes
                for phase in [
                    p for p in episode.phases if p in previous_episode.phases
                ]:
                    previous_phase = next(
                        (pp for pp in previous_episode.phases if pp.id == phase.id),
                        None,
                    )

                    # Phase status changes
                    if phase.status != previous_phase.status:
                        self.bot.logger.info(
                            f"api_changes | Changed Phase Status: {episode.title} {phase.outro_title or phase.intro_title} - {previous_phase.status} -> {phase.status}"
                        )
                        total_changes.append(FieldWrapper(f"PHASE '{phase.intro_title}' STATUS CHANGE",
                            f"**{previous_phase.status.name.replace('_', ' ')}** {Emojis.Stratagems.right} **{phase.status.name.replace('_', ' ')}**")
                        )

                    # Phase entries changes
                    if phase.entries != previous_phase.entries:
                        self.bot.logger.info(
                            f"api_changes | Changed Phase Entries: {episode.title} {phase.outro_title or phase.intro_title} - {previous_phase.entries} -> {phase.entries}"
                        )
                        total_changes.append(FieldWrapper(f"PHASE '{phase.intro_title}' ENTRIES CHANGE {Emojis.Decoration.alert_icon}",
                                f"**{previous_phase.entries}**"
                                      f"\n{Emojis.Stratagems.down}"
                                      f"\n**{phase.entries}**")
                        )

                    # Phase rewards changes
                    if phase.rewards != previous_phase.rewards:
                        self.bot.logger.info(
                            f"api_changes | Changed Phase Rewards: {episode.title} {phase.outro_title or phase.intro_title} - {previous_phase.rewards} -> {phase.rewards}"
                        )
                        total_changes.append(FieldWrapper(f"PHASE '{phase.intro_title}' REWARDS CHANGE {Emojis.Decoration.alert_icon}",
                            f"**{previous_phase.rewards}**"
                                  f"\n{Emojis.Stratagems.down}"
                                  f"\n**{phase.rewards}**")
                        )
        # warbonds
        for id, warbond in current_data.warbonds.items():
            if id not in previous_data.warbonds:
                self.bot.logger.info(f"api_changes | New Warbond: {warbond.name}")
                total_changes.append(FieldWrapper(f"NEW WARBOND {Emojis.Decoration.alert_icon}",
                    f"-# ID: **{warbond.id}**"
                          f"\n-# Pages: **{len(warbond.pages)}**"
                          f"\n-# Total cost: **{warbond.total_cost:,} Medals**"
                          f"\n-# Cost per page: {' / '.join([str(sum([i.cost for i in p.items])) for p in warbond.pages])}"))

        if total_changes != []:
            chunked_changes = [
                total_changes[i : i + 5]
                for i in range(0, len(total_changes), 5)
            ]
            for chunk in chunked_changes:
                embedslist = []
                for field in chunk:
                    embed = Embed()
                    embed.add_field(field.title, field.value, inline=False)
                    embedslist.append(embed)
                embeds = {
                    "en": embedslist
                }
                await self.bot.interface_handler.send_feature(
                    feature_type="api_changes",
                    content=embeds,
                )
            self.bot.logger.info(
                f"api_changes loop | sent out api changes for {len(total_changes)} total change(s) to {len(self.bot.interface_handler.api_changes)} channels in {(datetime.now(tz=timezone.utc) - aic_check_start).total_seconds():.2f} seconds"
            )

    @api_changes.before_loop
    async def before_api_changes(self):
        await self.bot.wait_until_ready()

    @api_changes.error
    async def api_changes_error(self, error: Exception) -> None:
        error_handler = self.bot.get_cog("ErrorHandlerCog")
        if error_handler:
            await error_handler.log_error(None, error, "api_changes loop")


def setup(bot: GalacticWideWebBot):
    bot.add_cog(APIChangesCog(bot))
