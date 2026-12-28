try:
    import matplotlib.pyplot as plt
    
    # Sample data: AI boom in the last 5 years
    years = ['2019', '2020', '2021', '2022', '2023']
    growth = [20, 35, 50, 75, 100]  # Growth percentage
    investments = [5, 15, 30, 45, 80]  # Investment in billion USD
    
    # Create the bar plot
    x = range(len(years))
    width = 0.35  # Bar width
    
    plt.bar(x, growth, width, label='Growth (%)', color='skyblue')
    plt.bar([i + width for i in x], investments, width, label='Investments (B USD)', color='orange')
    
    # Add labels, title, and legend
    plt.xlabel('Year')
    plt.ylabel('Growth / Investments')
    plt.title('AI Boom Over Last 5 Years')
    plt.xticks([i + width / 2 for i in x], years)
    plt.legend()
    
    # Display the plot
    plt.tight_layout()
    plt.show()
    abhi_x = input('press enter to close')
except Exception as err:
    print(err)
    abhi_x = input('press enter to close')