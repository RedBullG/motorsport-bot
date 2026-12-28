#!/bin/bash
# Spa v2: fotografii istorice (Marele Premiu al Belgiei pe ani, Eau Rouge, 24 de ore, motociclete)
export CAND_OUT=assets/longform/candidates_spa2 MINW=900 MAXN=260
ARGS=()
for y in 1925 1930 1931 1933 1934 1935 1937 1939 1947 1949 1950 1951 1952 1953 1954 1955 1956 1958 1960 1961 1962 1963 1964 1965 1966 1967 1968 1970 1983 1985 1987 1989 1990 1991 1992 1995 1996 1997 1998 2000 2001 2002 2004 2005 2007 2009 2010 2015 2017 2018 2021 2022 2023 2024; do
  ARGS+=("Category:$y Belgian Grand Prix")
done
ARGS+=("prefix:Eau Rouge" "prefix:Raidillon" "prefix:Spa 24 Hours" "prefix:24 Hours of Spa" "prefix:Ancienne Douane" "prefix:Masta" "prefix:Belgian motorcycle Grand Prix")
python scripts/fetch_photo_candidates.py "${ARGS[@]}"
