#!/bin/zsh

dir="$1"

echo "=============================================="
echo "Generating aligned images from FITS files...\n"
python3 CreateAlignedImages.py "$dir"
echo "\n------------------------------\n"

echo "Generating config files...\n"
python3 CreateConfigFiles.py  "$dir"
echo "\n------------------------------\n"

echo "Generating nircam.png...\n"
python3 CreateNircamComposite.py "$dir"
echo "\n------------------------------\n"

echo "Generating composite.png...\n"
python3 CreateFullComposite.py "$dir"
echo "\n------------------------------\n"

echo "Generating background composite...\n"
python3 CreateLayeredImage.py --config=config_background.yaml "$dir"
echo "\n------------------------------\n"

echo "Generating full composite...\n"
python3 CreateLayeredImage.py "$dir"
echo "\n------------------------------\n"

echo "=============================================="
