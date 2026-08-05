"""Rendering shared by every car: the house style, and the page skeleton.

Nothing here knows a car or a format. Anything that differs between two cars'
pages is passed in — the legend colours, the title, the sections. A renderer
that had to be told which vehicle it was drawing would not be a house style.

    style   the stylesheet: shared tokens and components, plus a slot for
            whatever one car genuinely needs that the others do not
    page    the document skeleton around it
"""
