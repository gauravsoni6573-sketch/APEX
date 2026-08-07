try:
    from PIL import Image
    img = Image.open('icon.png')
    img.save('icon.ico', format='ICO', sizes=[(256,256),(128,128),(64,64),(48,48),(32,32),(16,16)])
    print('icon.ico created OK')
except Exception as e:
    print(f'icon.ico skipped: {e}')
