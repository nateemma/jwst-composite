from psd_tools import PSDImage, Layer, Group
from PIL import Image
import sys
import os
import glob


def create_psd_from_pngs(files, layer_names, output_psd):
    psd = PSDImage.new(width=1024, height=1024, mode="RGB")  # Set canvas size
    for index, png_file in enumerate(png_files):
        image = Image.open(png_file)
        layer = Layer.from_pillow(image, name=f"{layer_names[index]}")
        psd.append(layer)
    psd.save(output_psd)


# Example usage
png_files = ["image1.png", "image2.png", "image3.png"]
output_psd = "output.psd"
create_psd_from_pngs(files, filters, output_psd)
