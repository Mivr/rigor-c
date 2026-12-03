"""python_bin.py GATE DIR: the programs of the Python gate under the names of ours, so that `tests/replay DIR CASES` asks the Python gate. GATE is a checkout at
64b6e93. Perl starts them, because it hands on the environment, the descriptors and the signals as they are. Of a traceback only the last line is kept, which
is what the C programs print. Goes with the Python gate."""
import os
import sys

TOOLS = {"bin2c": "gate/rigor_lib/bin2c.py", "enum2c": "gate/rigor_lib/enum2c.py", "po2c": "gate/rigor_lib/po2c.py", "sim_merge": "gate/rigor_lib/sim_merge.py",
         "mutate_gen": "mutate/gen.py", "mutate_tool": "mutate/tool.py"}
SCANNERS = {"cscan": "gate/rigor_lib/cscan.py", "facts_modes": "gate/rigor_lib/facts_modes.py", "facts_inert": "gate/rigor_lib/facts_inert.py",
            "tp_facts": "third_party/tp_facts.py", "structure_scan": "gate/rigor_lib/structure_scan.py"}
PERL = r"""#!/usr/bin/perl
use strict;
my ($python, $gate, $errors, %%scripts) = ('%s', '%s', "%s/errors.$$", %s);
my @words = @ARGV;
my $script = $scripts{''} // $scripts{shift(@words) // ''} // die "which program?\n";
my @start = ($python, '-I', '-B', "$gate/$script");
for my $i (1 .. $#words) { $words[$i] = "$gate/gate/rigor_lib/cscan.py" if $words[$i - 1] eq '--cscan' }
if ($script eq 'mutate/tool.py' && ($words[0] // '') eq 'collect-perf') {
  open my $rules, '<', "$gate/rules/mutate.bzl" or die;
  my ($text) = join('', <$rules>) =~ /^_PERF_COLLECT = \"\"\"(.*?)\"\"\"$/ms or die;
  $text =~ s/\\\\/\\/g;
  @start = ($python, '-I', '-B', '-c', "import sys\nsys.argv = ['', sys.argv[3], sys.argv[5]]\n$text");
}
my $child = fork // die;
if (!$child) {
  open STDERR, '>', $errors or die;
  exec { $python } @start, @words or die;
}
waitpid $child, 0;
my $status = $?;
open my $said, '<', $errors or die;
my $text = join '', <$said>;
unlink $errors;
$text =~ s/\A.*\n(?=[^\n]+\n*\z)//s if $text =~ /^(Traceback \(most recent call last\):|Exception in thread )/m;
$text =~ s/\A.*\n(?=[^\n]+\n*\z)//s if $0 =~ /rigor-scan$/ && $text =~ /^usage: (?!facts_modes\.py)/; # rigor-scan prints no usage
print STDERR $text;
kill $status & 127, $$ if $status & 127;
exit $status >> 8;
"""


def main(gate, directory):
    os.makedirs(directory, exist_ok=True)
    directory = os.path.abspath(directory)
    for name, scripts in [(tool, {"": path}) for tool, path in TOOLS.items()] + [("rigor-scan", SCANNERS)]:
        listed = ", ".join("'%s' => '%s'" % item for item in scripts.items())
        with open(os.path.join(directory, name), "w", encoding="ascii") as file:
            file.write(PERL % (sys.executable, os.path.abspath(gate), directory, listed))
        os.chmod(file.name, 0o755)


if __name__ == "__main__":
    main(*sys.argv[1:])
