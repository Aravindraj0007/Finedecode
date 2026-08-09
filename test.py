import asyncio
class MyError(Exception): pass
def run(): raise MyError('test')
async def main():
  try:
    await asyncio.wait_for(asyncio.to_thread(run), timeout=10)
  except MyError:
    print('CAUGHT MYERROR')
  except Exception as e:
    print('CAUGHT SOMETHING ELSE:', type(e))
asyncio.run(main())
