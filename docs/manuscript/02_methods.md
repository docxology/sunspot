# Methods {#sec:methods}

The metric loaders retain every observation whose UTC calendar date falls
between the run's start and end dates, including both dates. For example,
a timestamp just before midnight in New York can fall on the next UTC
date. A run ending on the earlier date excludes it. The alignment layer
then joins the daily series by date. A known zero-count activity day can
enter the paired analysis. A date with a missing geophysical measurement
is omitted from the paired analysis.

Reports include Pearson correlation for a linear association, Spearman
correlation for rank association, and Kendall correlation for concordance.
The lag profile evaluates association after shifting one series against the
other. A rolling view repeats the selected statistic over moving windows.
Depending on the run options and available overlap, further exports can
include prewhitened cross-correlation, autocorrelation diagnostics,
periodograms, and resampling intervals.

The local tests check parser behavior using saved file snippets and report
behavior with synthetic daily input. The archived report and plot in this
paper are replayed as recorded artifacts without rerunning acquisition or
estimating another association.
