#!/bin/zsh

# Define an array of directory names
directories=("ARP142"  \
"Cartwheel"  \
"CassiopeiaA"  \
"HH46"  \
"L483"  \
"M16"  \
"NGC3132"  \
"Serpens"  \
"TarantulaNebula"  \
"WR124" \
"NGC628" \
"NGC7320" )

# Iterate over each directory and call the Python script
for dir in $directories; do
    python3 CreateAlignedImages.py "$dir"
    python3 CreateNircamComposite.py "$dir"
    python3 CreateFullComposite.py "$dir"
    python3 CreateLayeredImage.py --config=config_background.yaml "$dir"
    python3 CreateLayeredImage.py "$dir"
done
