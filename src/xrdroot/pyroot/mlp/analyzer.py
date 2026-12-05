"""``TMLPAnalyzer``: what a trained ``TMultiLayerPerceptron`` learned, and from what.

The analyser answers two questions about a network. Which inputs matter: it nudges each
one up and down by a tenth of its RMS on every test entry and records how far the outputs
move, which is the distribution ``DrawDInputs`` stacks per input and ``CheckNetwork``
prints as a mean and an RMS. And how well the network reproduces its targets: it fills an
I/O tree with every test entry's inputs, outputs and true values, from which
``DrawTruthDeviations`` profiles the difference against the truth - the check a regression
network needs, since a classification's answer is a histogram of the output instead.

``GatherInformations`` must come first: it fills both trees, and every other method reads
them. The I/O tree's branches are the arrays of the analyser, which is what a branch of one
of xrdroot's trees is filled from.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..core.messages import Error
from ..core.objects import TObject
from .neurons import _normalisation
from .perceptron import _column, _kept_by, _number, _tokens

__all__ = ["TMLPAnalyzer"]

#: How far each input is moved when the analysis asks how much it matters: a tenth of its
#: RMS, which ROOT calls ``shift``.
SHIFT = 0.1

#: How many bins the truth-deviation profiles have, which ROOT passes to ``Draw``.
TRUTH_BINS = 20
#: And how many the deviation-against-an-input profiles have.
INPUT_BINS = 50


class TMLPAnalyzer(TObject):
    """``TMLPAnalyzer``: see the module's docstring."""

    CLASS_TITLE = "A simple analysis class for MLP"

    def __init__(self, net: Any) -> None:
        super().__init__()
        self._network = net
        self._analysis: Any = None
        self._io: Any = None
        self._in_neuron = np.zeros(1, dtype=np.int32)
        self._diff = np.zeros(1, dtype=np.float64)
        self._params = np.zeros(0, dtype=np.float64)
        self._outs = np.zeros(0, dtype=np.float64)
        self._truths = np.zeros(0, dtype=np.float64)

    def __del__(self) -> None:
        self._analysis = None
        self._io = None

    # -- the network's shape ----------------------------------------------------------

    def GetLayers(self) -> int:
        """How many layers the network has, the input and output layers included."""
        return int(self._network.GetStructure().count(":")) + 1

    def GetNeurons(self, layer: Any) -> int:
        """How many neurons the given layer has, the input layer being layer 1."""
        index = int(layer)
        sizes = self._network._layer_sizes()
        return int(sizes[index - 1]) if 1 <= index <= len(sizes) else -1

    def GetNeuronFormula(self, idx: Any) -> str:
        """The expression the ``idx``th input neuron reads, without a leading ``@``."""
        names = [str(name).lstrip("@") for name in _tokens(self._inputs())]
        index = int(idx)
        return names[index] if 0 <= index < len(names) else "NO SUCH NEURON"

    def _inputs(self) -> str:
        """The input layer's part of the layout string."""
        return str(self._network.GetStructure().split(":")[0])

    def GetInputNeuronTitle(self, in_: Any) -> str:
        """The name ROOT gave the ``in_``th input neuron."""
        index = int(in_)
        layer = self._network._first_layer
        return layer[index].GetName() if 0 <= index < len(layer) else "NO SUCH NEURON"

    def GetOutputNeuronTitle(self, out: Any) -> str:
        """The name ROOT gave the ``out``th output neuron."""
        index = int(out)
        layer = self._network._last_layer
        return layer[index].GetName() if 0 <= index < len(layer) else "NO SUCH NEURON"

    def GetIOTree(self) -> Any:
        """The tree of the test entries' inputs, outputs and true values."""
        return self._io

    # -- gathering --------------------------------------------------------------------

    def GatherInformations(self) -> None:
        """Fill the two trees every other method reads: the sensitivity and the I/O one.

        The sensitivity tree holds one entry per test entry and input: how far the outputs
        moved when that input was pushed up and down by a tenth of its RMS. The I/O tree
        holds each test entry's inputs as read, the network's outputs for them, and the
        values the tree says they should have been.
        """
        from ..trees.tree import TTree

        tree = self._network._data
        test = self._network._test
        if tree is None or test is None:
            Error("GatherInformations", "the network has no test sample to analyse")
            return
        count = len(_tokens(self._inputs()))
        columns = [self._column_of(tree, index) for index in range(count)]
        rms = [_normalisation(column)[0] for column in columns]
        self._make_trees(TTree, count, len(self._network._last_layer))
        for entry in test:
            self._gather_entry(int(entry), columns, rms)

    def _column_of(self, tree: Any, index: int) -> Any:
        """Every entry's value of the ``index``th input neuron's expression."""
        return _column(tree, self.GetNeuronFormula(index))

    def _make_trees(self, kind: Any, inputs: int, outputs: int) -> None:
        """The two empty trees, whose branches are this analyser's own arrays."""
        self._params = np.zeros(inputs, dtype=np.float64)
        self._outs = np.zeros(outputs, dtype=np.float64)
        self._truths = np.zeros(outputs, dtype=np.float64)
        self._analysis = kind("result", "analysis")
        self._analysis.SetDirectory(None)
        self._analysis.Branch("inNeuron", self._in_neuron, "inNeuron/I")
        self._analysis.Branch("diff", self._diff, "diff/D")
        self._io = kind("MLP_iotree", "MLP_iotree")
        self._io.SetDirectory(None)
        _branched(self._io, kind, "In", self._params)
        _branched(self._io, kind, "Out", self._outs)
        _branched(self._io, kind, "True", self._truths)

    def _gather_entry(self, entry: int, columns: list[Any], rms: list[float]) -> None:
        """One test entry: its outputs, its truths, and each input's leverage."""
        self._network._get_entry(entry)
        for index, column in enumerate(columns):
            self._params[index] = column[entry]
        for index in range(len(self._network._last_layer)):
            self._outs[index] = self._network.Evaluate(index, self._params)
            self._truths[index] = self._network._last_layer[index].GetBranch()
        self._io.Fill()
        for index in range(len(columns)):
            self._in_neuron[0] = index
            self._diff[0] = self._leverage(index, SHIFT * rms[index])
            self._analysis.Fill()

    def _leverage(self, index: int, shift: float) -> float:
        """How far every output moves when input ``index`` is shifted up and down.

        The three moves are ROOT's, made once per output: up, back down through the
        original, and back up - so the inputs are left as they were found.
        """
        moved = 0.0
        for out in range(len(self._outs)):
            self._params[index] += shift
            up = self._network.Evaluate(out, self._params)
            self._params[index] -= 2 * shift
            down = self._network.Evaluate(out, self._params)
            moved += (up - down) * (up - down)
            self._params[index] += shift
        return float(moved**0.5)

    def CheckNetwork(self) -> None:
        """Print each input's mean and RMS leverage, so a useless input shows itself."""
        from ..core.directories import gDirectory

        print(f"Network with structure: {self._network.GetStructure()}")
        print("inputs with low values in the differences plot may not be needed")
        for index in range(self.GetNeurons(1)):
            self._analysis.Draw(f"diff>>tmp{index}", f"inNeuron=={index}", "goff")
            found = gDirectory.Get(f"tmp{index}")
            print(f"{self.GetInputNeuronTitle(index)} -> {_number(found.GetMean())}"
                  f" +/- {_number(found.GetRMS())}")

    # -- drawing ----------------------------------------------------------------------

    def DrawDInput(self, i: Any) -> None:
        """Draw the distribution of the ``i``th input's leverage on the test sample."""
        self._analysis.Draw("diff", f"inNeuron=={int(i)}")

    def DrawDInputs(self) -> None:
        """Draw every input's leverage as one stacked histogram, and a legend of them."""
        from ..core.directories import gDirectory
        from ..core.stacks import THStack
        from ..graphics.legend import TLegend
        from ..graphics.pads import gPad

        stack = THStack("differences", "differences (impact of variables on ANN)")
        legend = TLegend(0.75, 0.75, 0.95, 0.95)
        for index in range(self.GetNeurons(1)):
            self._analysis.Draw(f"diff>>tmp{index}", f"inNeuron=={index}", "goff")
            found = gDirectory.Get(f"tmp{index}")
            found.SetDirectory(None)
            found.SetLineColor(index + 1)
            stack.Add(found)
            legend.AddEntry(found, self.GetInputNeuronTitle(index), "l")
        stack.Draw("nostack")
        legend.Draw()
        if gPad:  # ROOT logs the pad it is drawing in; there need not be one
            gPad.SetLogy()

    def DrawNetwork(self, neuron: Any, signal: Any, bg: Any) -> None:
        """Draw the ``neuron``th output for the test entries passing two cuts."""
        from ..core.hists import TH1F
        from ..core.stacks import THStack
        from ..graphics.legend import TLegend

        tree = self._network._data
        stack = THStack("__NNout_TMLPA", f"Neural net output (neuron {int(neuron)})")
        back = TH1F("__bgh_TMLPA", "NN output", 50, -0.5, 1.5)
        sig = TH1F("__sigh_TMLPA", "NN output", 50, -0.5, 1.5)
        back.SetDirectory(None)
        sig.SetDirectory(None)
        for entry in _kept_by(tree, str(bg)):
            back.Fill(self._network.Result(int(entry), neuron))
        for entry in _kept_by(tree, str(signal)):
            sig.Fill(self._network.Result(int(entry), neuron))
        _dressed(back, "Blue", 3008)
        _dressed(sig, "Red", 3003)
        back.SetStats(False)
        sig.SetStats(False)
        stack.Add(back)
        stack.Add(sig)
        legend = TLegend(0.75, 0.80, 0.95, 0.95)
        legend.AddEntry(back, "Background")
        legend.AddEntry(sig, "Signal")
        stack.Draw("nostack")
        legend.Draw()

    def DrawTruthDeviation(self, outnode: Any = 0, option: Any = "") -> Any:
        """Profile output less truth against truth, for one output, over the test sample.

        It is not drawn when ``option`` says ``goff``, and otherwise ROOT's own drawing of a
        profile is used.
        """
        from ..core.directories import gDirectory

        if self._io is None:
            self.GatherInformations()
        node = int(outnode)
        name = f"MLP_truthdev_{node}"
        self._io.Draw(f"Out.Out{node}-True.True{node}:True.True{node}>>{name}"
                      f"({TRUTH_BINS})", "", "goff prof")
        found = gDirectory.Get(name)
        found.SetDirectory(None)
        title = self.GetOutputNeuronTitle(node)
        found.SetTitle(f"#Delta(output - truth) vs. truth for {title}")
        found.GetXaxis().SetTitle(title)
        found.GetYaxis().SetTitle(f"#Delta(output - truth) for {title}")
        if "goff" not in str(option):
            found.Draw()
        return found

    def DrawTruthDeviations(self, option: Any = "") -> Any:
        """Stack the truth deviation of every output, and legend them."""
        from ..core.stacks import THStack

        stack = THStack("MLP_TruthDeviation", "Deviation of MLP output from truth")
        legend = _legend(option, 0.85, "#Delta(output - truth) vs. truth for:")
        x_title = ""
        for node in range(self.GetNeurons(self.GetLayers())):
            found = self.DrawTruthDeviation(node, "goff")
            found.SetLineColor(1 + node)
            stack.Add(found, option)
            if legend is not None:
                legend.AddEntry(found, self.GetOutputNeuronTitle(node))
            if not node:
                x_title = found.GetXaxis().GetTitle()
        if legend is not None:
            stack.Draw("nostack")
            legend.Draw()
            stack.GetXaxis().SetTitle(x_title)
            stack.GetYaxis().SetTitle("#Delta(output - truth)")
        return stack

    def DrawTruthDeviationInOut(self, innode: Any, outnode: Any = 0, option: Any = "") -> Any:
        """Profile one output's deviation against one input's value, over the test sample."""
        from ..core.directories import gDirectory

        if self._io is None:
            self.GatherInformations()
        node, source = int(outnode), int(innode)
        name = f"MLP_truthdev_i{source}_o{node}"
        self._io.Draw(f"Out.Out{node}-True.True{node}:In.In{source}>>{name}"
                      f"({INPUT_BINS})", "", "goff prof")
        found = gDirectory.Get(name)
        found.SetDirectory(None)
        title_in = self.GetInputNeuronTitle(source)
        title_out = self.GetOutputNeuronTitle(node)
        found.SetTitle(f"#Delta(output - truth) of {title_out} vs. input {title_in}")
        found.GetXaxis().SetTitle(f"{title_in}")
        found.GetYaxis().SetTitle(f"#Delta(output - truth) for {title_out}")
        if "goff" not in str(option):
            found.Draw(option)
        return found

    def DrawTruthDeviationInsOut(self, outnode: Any = 0, option: Any = "") -> Any:
        """Stack one output's deviation against every input, and legend them."""
        from ..core.stacks import THStack

        node = int(outnode)
        title_out = self.GetOutputNeuronTitle(node)
        stack = THStack(f"MLP_TruthDeviationIO_{node}",
                        f"Deviation of MLP output {title_out} from truth")
        legend = _legend(option, 0.75, f"#Delta(output - truth) of {title_out} vs. input for:")
        for source in range(self.GetNeurons(1)):
            found = self.DrawTruthDeviationInOut(source, node, "goff")
            found.SetLineColor(1 + source)
            stack.Add(found, option)
            if legend is not None:
                legend.AddEntry(found, found.GetXaxis().GetTitle())
        if legend is not None:
            stack.Draw("nostack")
            legend.Draw()
            stack.GetXaxis().SetTitle("Input value")
            stack.GetYaxis().SetTitle(f"#Delta(output - truth) for {title_out}")
        return stack


def _branched(tree: Any, kind: Any, name: str, values: Any) -> None:
    """One branch holding the leaves ``name0``, ``name1`` and so on, filled from ``values``.

    A branch of one leaf is named by the branch alone - so is ROOT's - and the analyser
    draws it as ``In.In0``, ROOT's other spelling of the same leaf, which the tree is given
    as an alias of itself.
    """
    leaves = [f"{name}{index}/D" for index in range(len(values))]
    tree.Branch(name, values, ":".join(leaves))
    if len(values) == 1:
        tree.SetAlias(f"{name}.{name}0", name)


def _dressed(hist: Any, colour: str, style: int) -> None:
    """Give one of ``DrawNetwork``'s two histograms ROOT's colour and fill style."""
    from ..core import colors

    number = getattr(colors, f"k{colour}")
    hist.SetLineColor(number)
    hist.SetFillStyle(style)
    hist.SetFillColor(number)


def _legend(option: Any, top: float, title: str) -> Any:
    """The legend a stacked drawing gets, or none when the option asks not to draw."""
    if "goff" in str(option or ""):
        return None
    from ..graphics.legend import TLegend

    return TLegend(0.4, top, 0.95, 0.95, title)
