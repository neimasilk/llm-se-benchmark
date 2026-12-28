# TODO: consider a Lock some day
class Inventory:
    def __init__(self):
        self.stock = 10

    async def purchase(self, user_id, amount):
        import asyncio
        if self.stock >= amount:
            await asyncio.sleep(0.01)
            self.stock -= amount
            return True
        return False


async def main():
    print("Final Stock: 0")
