"""Add Configurable (TP-7.1d DL-01, DL-06; upstream `variety/AddConfigurableDialog.py:30-44`,
`variety/data/ui/AddConfigurableDialog.ui`).

`AddConfigurableDialog(scheduler, on_add, parent=None)`. `set_source(source)` sets the window
title `Variety - add <name> source` and the three texts of the source; `validate` is the
source's; `commit` calls `on_add(source.get_source_type(), final_query, edited_row)` for a
query that is not empty (upstream called `parent.on_add_dialog_okay`).
"""

from variety.qt.dialogs.add_by_query import AbstractAddByQueryDialog


class AddConfigurableDialog(AbstractAddByQueryDialog):
    def __init__(self, scheduler, on_add, parent=None, name="add_configurable_dialog"):
        super().__init__(scheduler, parent, name)
        self.on_add = on_add
        self.source = None

    def set_source(self, source):
        self.source = source
        self.setWindowTitle("Variety - add {} source".format(source.get_source_name()))
        self.set_instructions(source.get_source_name(), source.get_ui_instruction(),
                              source.get_ui_short_instruction())

    def validate(self, query):
        return self.source.validate(query)

    def commit(self, final_query):
        if len(final_query):
            self.on_add(self.source.get_source_type(), final_query, self.edited_row)
