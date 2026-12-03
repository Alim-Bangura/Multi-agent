
import os
import asyncio
import discord

from opencode_client import ask_agent
from collaboration import CollaborationManager



AUTHORIZED_USER_ID = 805522597446025286 
AUTHORIZED_SERVER_ID = 1577001804183638186 
DEVELOPER_BOT_ID = 1577002719300817037 
REVIEWER_BOT_ID = 1577151588169154744 
COLLABORATION_CHANNEL_ID = 1577001910576091299

MAX_AGENT_TURNS = 6

collaboration = CollaborationManager(MAX_AGENT_TURNS)

bots = {}
execution_lock = asyncio.Lock()


async def send_output(channel, output):
    for start in range(0, len(output), 1900):
        await channel.send(
            output[start:start + 1900],
            allowed_mentions=discord.AllowedMentions.none()
        )


async def publish(agent_name, response, task_id, turn):
    bot = bots[agent_name]

    channel = bot.get_channel(COLLABORATION_CHANNEL_ID)

    if channel is None:
        raise RuntimeError("Collaboration channel unavailable.")

    output = (
        f"**{agent_name} ({bot.role})**\n"
        f"Task: `{task_id}` | Turn: {turn}/{MAX_AGENT_TURNS}\n\n"
        f"{response}"
    )

    await send_output(channel, output)


class AgentBot(discord.Client):

    def __init__(self, name, role, expected_id):
        intents = discord.Intents.default()
        intents.message_content = True

        super().__init__(intents=intents)

        self.agent_name = name
        self.role = role
        self.expected_id = expected_id

    async def on_ready(self):
        if self.user.id != self.expected_id:
            print(f"[ERROR] Incorrect bot ID for {self.agent_name}")
            await self.close()
            return

        print(f"[ONLINE] {self.agent_name}")
        print(f"Discord account: {self.user}")
        print(f"Role: {self.role}")
        print("-----------------------------")

    async def on_message(self, message):

        if message.author.bot:
            return

        if message.guild is None:
            return

        if message.guild.id != AUTHORIZED_SERVER_ID:
            return

        if message.author.id != AUTHORIZED_USER_ID:
            return

        if self.user not in message.mentions:
            return

        content = message.content.replace(
            f"<@{self.user.id}>", ""
        ).replace(
            f"<@!{self.user.id}>", ""
        ).strip()

        if not content:
            await message.channel.send(
                f"{self.agent_name} is listening."
            )
            return

        # Supervisor stop command.
        if content.lower() == "!stop":
            if message.channel.id != COLLABORATION_CHANNEL_ID:
                return

            if collaboration.active_task:
                collaboration.stop()

                await message.channel.send(
                    "Stop requested. Collaboration will end "
                    "after the current agent execution."
                )
            else:
                await message.channel.send(
                    "No active collaboration task."
                )

            return

        # Prevent overlapping OpenCode operations.
        if execution_lock.locked():
            await message.channel.send(
                "An agent task is currently active."
            )
            return

        async with execution_lock:

            try:

                # Autonomous collaboration command.
                if content.lower().startswith("!collab "):

                    if message.channel.id != COLLABORATION_CHANNEL_ID:
                        await message.channel.send(
                            "Use the designated collaboration channel."
                        )
                        return

                    if not all(
                        bot.is_ready() for bot in bots.values()
                    ):
                        await message.channel.send(
                            "Both agents must be online."
                        )
                        return

                    objective = content[len("!collab "):].strip()

                    if not objective:
                        await message.channel.send(
                            "Please provide a task objective."
                        )
                        return

                    await message.channel.send(
                        f"**Collaboration started by {self.agent_name}.**"
                    )

                    result = await collaboration.run(
                        self.agent_name,
                        objective,
                        publish
                    )

                    await message.channel.send(
                        f"**Collaboration ended:** {result}"
                    )

                # Ordinary human-to-agent communication.
                else:
                    print(f"[REQUEST] {self.agent_name}")

                    async with message.channel.typing():
                        response = await ask_agent(
                            self.agent_name,
                            content
                        )

                    await send_output(
                        message.channel,
                        f"**{self.agent_name} ({self.role})**\n"
                        f"{response}"
                    )

                    print(f"[RESPONSE] {self.agent_name}")

            except Exception as error:
                print(
                    f"[ERROR] {self.agent_name}: "
                    f"{type(error).__name__}"
                )

                await message.channel.send(
                    "An execution error occurred."
                )


async def main():

    developer_token = os.getenv("DEVELOPER_BOT_TOKEN")
    reviewer_token = os.getenv("REVIEWER_BOT_TOKEN")

    if not developer_token or not reviewer_token:
        raise RuntimeError("Discord bot tokens are missing.")

    if not all([
        AUTHORIZED_USER_ID,
        AUTHORIZED_SERVER_ID,
        DEVELOPER_BOT_ID,
        REVIEWER_BOT_ID,
        COLLABORATION_CHANNEL_ID
    ]):
        raise RuntimeError("Configure all Discord IDs first.")

    if DEVELOPER_BOT_ID == REVIEWER_BOT_ID:
        raise RuntimeError("Agent bot IDs must be different.")

    riley = AgentBot(
        "Riley",
        "Developer",
        DEVELOPER_BOT_ID
    )

    jerry = AgentBot(
        "Jerry",
        "Reviewer",
        REVIEWER_BOT_ID
    )

    bots["Riley"] = riley
    bots["Jerry"] = jerry

    async with riley, jerry:
        await asyncio.gather(
            riley.start(developer_token),
            jerry.start(reviewer_token)
        )


if __name__ == "__main__":
    asyncio.run(main())
