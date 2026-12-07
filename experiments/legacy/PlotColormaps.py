import numpy as np
import matplotlib.pyplot as plt
import FilterUtils

def display_colormaps():
    """
    Display  colormaps organized by category,
    with at most 4 colormaps per row
    """

    cmaps = [
        "background",
        "custom_cool",
        "custom_hot",
        "magma",
        "inferno",
        "plasma",
        "viridis",
        "cividis",
        "CMRmap",
        "afmhot",
        "cool",
        "coolwarm",
        "gist_heat",
        "hot",
    ]
    print(f"Available colormaps:\n{cmaps}")

    # First define the known categories
    categories = {
        'NIRCam': FilterUtils.get_nircam_filter_list(),
        'MIRI': FilterUtils.get_miri_filter_list(),
        'Standard': ['viridis', 'plasma', 'inferno', 'magma', 'cividis', 'hot', 'afmhot']
    }

    # Create set of all categorized colormaps
    categorized_cmaps = set()
    for category_maps in categories.values():
        categorized_cmaps.update(category_maps)

    # Add miscellaneous category for remaining colormaps
    categories['Miscellaneous'] = [
        cmap for cmap in cmaps
        if cmap not in categorized_cmaps
    ]

    # Create gradient data
    gradient = np.linspace(0, 1, 256)
    gradient = np.vstack((gradient, gradient))

    # Calculate layout
    max_cols = 4  # Maximum number of colormaps per row
    total_height = 0
    rows_per_category = {}

    for category, cmaps_list in categories.items():
        n_rows = int(np.ceil(len(cmaps_list) / max_cols))
        rows_per_category[category] = n_rows
        total_height += n_rows

    # Create figure
    fig = plt.figure(figsize=(12, 2 * total_height))
    fig.suptitle('Colormaps by Category', fontsize=14, y=0.95)

    # Initialize the subplot counter
    current_position = 0

    # Plot each category
    for category, cmaps_list in categories.items():
        n_rows = rows_per_category[category]
        n_maps = len(cmaps_list)

        # Add category title
        plt.figtext(0.08, 1 - (current_position + 0.5) / total_height, 
                   category, fontsize=10, weight='bold')

        for i, cmap in enumerate(cmaps_list):
            # Calculate row and column position
            row = i // max_cols
            col = i % max_cols

            # Create subplot for this colormap
            ax = plt.subplot2grid((total_height, max_cols), 
                                (current_position + row, col),
                                colspan=1, rowspan=1)

            # Display colormap
            ax.imshow(gradient, aspect='auto', cmap=FilterUtils.get_cmap_by_name(cmap))
            ax.set_title(cmap, fontsize=8, pad=3)
            ax.set_xticks([])
            ax.set_yticks([])

        # Update the position counter
        current_position += n_rows

    plt.tight_layout()
    plt.subplots_adjust(top=0.95)
    plt.show()

if __name__ == '__main__':
    display_colormaps()
