#!/bin/zsh

# Function to show usage information
usage() {
    echo "Usage: $0 [OPTIONS]"
    echo "Process all subdirectories in the current directory, excluding those starting with '_'"
    echo ""
    echo "Options:"
    echo "  -n, --nircam      Perform NIRCAM processing"
    echo "  -c, --composite   Create composite images"
    echo "  -b, --background  Process backgrounds"
    echo "  -f, --full        Perform full processing"
    echo "  -a, --align       Align images"
    echo "  -h, --help        Display this help message"
    exit 1
}

# Function definitions for each processing type
process_nircam() {
    local dir=$1
    echo "Creating NIRCAM composite for $dir"
    python3 CreateNircamComposite.py $dir
}

process_composite() {
    local dir=$1
    echo "Creating full composite image for $dir"
    python3 CreateFullComposite.py $dir
}

process_background() {
    local dir=$1
    echo "Creating background image for $dir"
    python3 CreateLayeredImage.py --config=config_background.yaml $dir
}

process_full() {
    local dir=$1
    echo "Creating full layered  image for $dir"
    python3 CreateLayeredImage.py --config=config.yaml $dir
}

process_align() {
    local dir=$1
    echo "Aligning images in $dir"
    python3 CreateAlignedImages.py $dir
}

# Default is no operation selected
NIRCAM=false
COMPOSITE=false
BACKGROUND=false
FULL=false
ALIGN=false

# Parse command line options
while [[ $# -gt 0 ]]; do
    case $1 in
        -n|--nircam)
            NIRCAM=true
            shift
            ;;
        -c|--composite)
            COMPOSITE=true
            shift
            ;;
        -b|--background)
            BACKGROUND=true
            shift
            ;;
        -f|--full)
            FULL=true
            shift
            ;;
        -a|--align)
            ALIGN=true
            shift
            ;;
        -h|--help)
            usage
            ;;
        *)
            echo "Unknown option: $1"
            usage
            ;;
    esac
done

# Check if at least one operation was selected
if ! $NIRCAM && ! $COMPOSITE && ! $BACKGROUND && ! $FULL && ! $ALIGN; then
    echo "Error: You must specify at least one operation"
    usage
fi

# Process each subdirectory
for dir in */; do
    # Skip directories starting with "_"
    if [[ $dir == _* ]]; then
        echo "Skipping $dir (starts with underscore)"
        continue
    fi
    
    echo "Processing directory: $dir"
    
    # Run selected operations
    if $NIRCAM; then
        process_nircam "$dir"
    fi
    
    if $COMPOSITE; then
        process_composite "$dir"
    fi
    
    if $BACKGROUND; then
        process_background "$dir"
    fi
    
    if $FULL; then
        process_full "$dir"
    fi
    
    if $ALIGN; then
        process_align "$dir"
    fi
    
    echo "Finished processing $dir"
    echo "------------------------"
done

echo "All processing complete!"