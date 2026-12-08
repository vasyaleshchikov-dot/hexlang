import json


class S:
    def __init__(self):
        self.agent_count = 3
        self.target_days = 2
        self.ticks_per_day = 10


agents = []
for i in range(3):
    agents.append(Agent(id="a" + str(i), name="Agent" + str(i), role="citizen", persona="p", goal="g"))

world = World(S(), agents)
print("locations", len(world.locations))
print("ids", sorted(world.locations.keys())[:6])
who = world.get_agent("a0")
print("move", world.apply_action(who, "move", {"location": "plaza"}))
print("work", world.apply_action(who, "work", {}))
print("eat", world.apply_action(who, "eat", {}))
print("speak", world.apply_action(who, "speak", {"text": "hello"}))
print("gather", world.apply_action(who, "gather", {}))
print("state", who.location, who.credits, who.food_inventory)
print("events", len(world.events))
print("alive", len(world.alive_agents))
print("occupied", len(world.occupied))
print("actions", len(world.actions_this_tick))
print("farm_food", world.resources["farm"].food)
snapshot = world.state_snapshot()
print("snapshot", snapshot["day"], snapshot["tick"], snapshot["location_count"], len(snapshot["agents"]))
