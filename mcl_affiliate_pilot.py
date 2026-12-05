"""Owner-provided A8 creatives for the approved article pilot."""

CREATIVES = {
    ("makers_job", "a8_003"): '''<a href="https://px.a8.net/svt/ejp?a8mat=4BGCF8+F75F9E+5B0Y+TSBE9" rel="nofollow">
<img border="0" width="300" height="250" alt="" src="https://www22.a8.net/svt/bgt?aid=261103076919&wid=003&eno=01&mid=s00000024757005003000&mc=1"></a>
<img border="0" width="1" height="1" src="https://www11.a8.net/0.gif?a8mat=4BGCF8+F75F9E+5B0Y+TSBE9" alt="">''',
    ("onecareer", "a8_003"): '''<a href="https://px.a8.net/svt/ejp?a8mat=4BEHXF+78RXAA+5O7E+BXB8X" rel="nofollow">
<img border="0" width="300" height="250" alt="" src="https://www28.a8.net/svt/bgt?aid=261016899438&wid=003&eno=01&mid=s00000026465002003000&mc=1"></a>
<img border="0" width="1" height="1" src="https://www12.a8.net/0.gif?a8mat=4BEHXF+78RXAA+5O7E+BXB8X" alt="">''',
    # A8 supplies wid=003 in the image URL for this creative as well.
    ("onecareer", "a8_014"): '''<a href="https://px.a8.net/svt/ejp?a8mat=4BEHXF+78RXAA+5O7E+BZO4H" rel="nofollow">
<img border="0" width="300" height="250" alt="" src="https://www24.a8.net/svt/bgt?aid=261016899438&wid=003&eno=01&mid=s00000026465002014000&mc=1"></a>
<img border="0" width="1" height="1" src="https://www17.a8.net/0.gif?a8mat=4BEHXF+78RXAA+5O7E+BZO4H" alt="">''',
}

# Keep the existing slot on these pages; removing a row restores its prior creative.
PILOT_CREATIVE_BY_ARTICLE = {
    "production-engineering-career": "a8_003",
    "manufacturer-salary-10m-career": "a8_003",
    "machine-tool-makers-comparison": "a8_003",
    "fa-robotics-maker-comparison": "a8_014",
}

DISCOVERY_AD_MARKER = "<!-- MCL_DISCOVERY_AD -->"
DISCOVERY_AD_CANDIDATES = {
    "auto-parts-salary-profit": "部品メーカーの製品や担当職種を絞ったら、気になる企業の中途の選考情報を調べられます。",
    "manufacturer-salary-ranking-2026": "候補企業の平均給与を調べたら、中途の選考体験談や企業情報も確認できます。",
    "semiconductor-equipment-salary-profit": "担当したい装置や工程が決まったら、気になる企業の中途の選考情報を調べられます。",
}

# Enable only after the owner confirms placement requirements for the article URL.
APPROVED_DISCOVERY_ADS = frozenset()
