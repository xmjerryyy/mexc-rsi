
from PIL import Image
img = Image.open("app_icon.jpg")
img.save("app_icon.ico", format='ICO', sizes=[(256, 256)])
